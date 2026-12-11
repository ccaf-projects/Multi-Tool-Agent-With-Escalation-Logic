"""Backend operations behind the MCP tools get_customer, lookup_order,
process_refund and escalate_to_human.

These stand in for the CRM, order and payments systems and use the mock
records in tools/mock_data.py. Each takes a validated input model and returns
{"success": True, ...} or {"success": False, "error": {...}}. Policy limits
are not checked here: the interceptor applies them before these run.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .models.tool_inputs import (
    CaseEscalationInput,
    EscalateToHumanInput,
    GetCustomerInput,
    LookupOrderInput,
    OrderLookupInput,
    ProcessRefundInput,
    ReturnRequestInput,
)
from .tools import case_escalation, order_lookup, return_request
from .tools.mock_data import (
    INVOICE_REFUNDS,
    MOCK_ACCOUNTS,
    MOCK_BILLING,
    MOCK_ORDERS,
    NEW_DISPUTES,
    find_customer_by_email,
    find_invoice,
    find_item,
    open_dispute_for,
)

UNIDENTIFIED_CUSTOMER = "UNIDENTIFIED"


def _error(category: str, description: str) -> dict:
    return {"success": False, "error": {"errorCategory": category, "isRetryable": False,
                                        "description": description}}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def get_customer(data: GetCustomerInput) -> dict:
    """Customer profile plus billing summary, by customer ID and/or email."""
    by_id = MOCK_ACCOUNTS.get(data.customer_id) if data.customer_id else None
    by_email = find_customer_by_email(data.email) if data.email else None

    if data.customer_id and not by_id:
        return _error("validation", f"No customer found with customer_id {data.customer_id}")
    if data.email and not by_email:
        return _error("validation", f"No customer found with email {data.email}")
    if by_id and by_email and by_id["customerId"] != by_email["customerId"]:
        return _error("permission", "The customer ID and email belong to different customers. "
                                    "Do not reveal either record; ask the customer to confirm.")

    account = by_id or by_email
    billing = MOCK_BILLING.get(account["customerId"], {})
    disputes = billing.get("disputes", []) + [
        d for d in NEW_DISPUTES.values() if d["customerId"] == account["customerId"]
    ]
    invoices = [
        {**inv, "refunded": inv["invoiceId"] in INVOICE_REFUNDS}
        for inv in billing.get("invoices", [])
    ]
    return {
        "success": True,
        "customer": account,
        "billing": {
            "outstandingBalance": billing.get("outstandingBalance"),
            "currency": billing.get("currency"),
            "paymentMethod": billing.get("paymentMethod"),
            "invoices": invoices,
            "disputes": disputes,
        },
    }


async def lookup_order(data: LookupOrderInput) -> dict:
    return await order_lookup.execute(OrderLookupInput(customerId=data.customer_id, orderId=data.order_id))


async def _refund_order_item(data: ProcessRefundInput) -> dict:
    order = MOCK_ORDERS.get(data.order_id)
    item = find_item(order, data.sku) if order else None
    if item and data.amount is not None and data.amount > item["price"]:
        return _error("validation", f"Refund amount {data.amount:.2f} exceeds the item price "
                                    f"{item['price']:.2f}")

    created = await return_request.execute(ReturnRequestInput(
        customerId=data.customer_id, orderId=data.order_id, sku=data.sku,
        reason=data.reason, resolution="refund",
    ))
    if not created["success"]:
        return created
    rma = created["return"]
    amount = data.amount if data.amount is not None else rma["refundAmount"]
    rma["refundAmount"] = amount
    return {
        "success": True,
        "refund": {
            "refundId": f"RF-{uuid.uuid4().hex[:8].upper()}",
            "type": "order_item",
            "customerId": data.customer_id,
            "orderId": data.order_id,
            "sku": data.sku,
            "amount": amount,
            "refundTo": "original payment method",
            "returnId": rma["returnId"],
            "returnLabel": "emailed to the customer; refund is issued when the item is received",
            "status": "awaiting_return",
            "createdAt": _now(),
        },
    }


async def _refund_invoice(data: ProcessRefundInput) -> dict:
    invoice = find_invoice(data.customer_id, data.invoice_id)
    if not invoice:
        return _error("validation", f"Invoice {data.invoice_id} not found for customer {data.customer_id}")
    if data.amount > invoice["amount"]:
        return _error("validation", f"Refund amount {data.amount:.2f} exceeds the invoice amount "
                                    f"{invoice['amount']:.2f}")
    if data.invoice_id in INVOICE_REFUNDS:
        return _error("validation", f"Invoice {data.invoice_id} was already refunded: "
                                    f"{INVOICE_REFUNDS[data.invoice_id]['refundId']}")
    dispute = open_dispute_for(data.customer_id, data.invoice_id)
    if dispute:
        return _error("validation", f"Invoice {data.invoice_id} has an open dispute "
                                    f"({dispute['disputeId']}); it must be resolved by the billing team")

    record = {
        "refundId": f"RF-{uuid.uuid4().hex[:8].upper()}",
        "type": "invoice_charge",
        "customerId": data.customer_id,
        "invoiceId": data.invoice_id,
        "amount": data.amount,
        "reason": data.reason,
        "refundTo": "original payment method",
        "status": "issued",
        "expectedIn": "5-10 business days",
        "createdAt": _now(),
    }
    INVOICE_REFUNDS[data.invoice_id] = record
    return {"success": True, "refund": record}


async def process_refund(data: ProcessRefundInput) -> dict:
    return await (_refund_order_item(data) if data.target == "order" else _refund_invoice(data))


async def escalate_to_human(data: EscalateToHumanInput, *, customer_verified: bool) -> dict:
    return await case_escalation.execute(CaseEscalationInput(
        reason=data.reason,
        customerId=data.customer_id or UNIDENTIFIED_CUSTOMER,
        requestedAction=data.requested_action,
        category=data.category,
        context={**data.context, "customerVerified": customer_verified},
    ))
