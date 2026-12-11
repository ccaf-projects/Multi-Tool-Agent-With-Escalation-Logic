"""Returns, billing disputes and account issues: tools, policy and escalation.

The policy runs in the shared interceptor, so these cover both the Agent SDK
hook and the Messages API orchestrator.
"""
import json

import pytest

from src.agent.interceptor import intercept_tool_call
from src.agent.models.tool_inputs import (
    BillingDisputeInput,
    CaseEscalationInput,
    OrderLookupInput,
    ReturnRequestInput,
)
from src.agent.orchestrator import run
from src.agent.session import SessionContext
from src.agent.tools import (
    billing_account,
    billing_dispute,
    case_escalation,
    customer_account,
    order_lookup,
    return_request,
)
from src.agent.tools.definitions import TOOL_DEFINITIONS
from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block


def _return(order="ORD-1001", sku="SKU-HEADPHONES", resolution="refund", customer="CUST-001",
            reason="defective"):
    return ReturnRequestInput(customerId=customer, orderId=order, sku=sku,
                              reason=reason, resolution=resolution)


def _dispute(invoice="INV-2024-002", amount=45.50, reason="incorrect_amount", customer="CUST-001"):
    return BillingDisputeInput(customerId=customer, invoiceId=invoice, disputedAmount=amount,
                               reason=reason, description="Charged more than expected")


# --- order lookup: the agent's tool for resolving "which order?" --------------

@pytest.mark.asyncio
async def test_order_lookup_lists_all_orders_newest_first():
    result = await order_lookup.execute(OrderLookupInput(customerId="CUST-001"))
    ids = [o["orderId"] for o in result["orders"]]
    assert ids == ["ORD-1004", "ORD-1003", "ORD-1001", "ORD-1002"]


@pytest.mark.asyncio
async def test_order_lookup_rejects_order_of_another_customer():
    result = await order_lookup.execute(OrderLookupInput(customerId="CUST-002", orderId="ORD-1001"))
    assert result["success"] is False
    assert result["error"]["errorCategory"] == "permission"


@pytest.mark.asyncio
async def test_order_lookup_shows_return_status_after_return():
    await return_request.execute(_return())
    result = await order_lookup.execute(OrderLookupInput(customerId="CUST-001", orderId="ORD-1001"))
    assert result["orders"][0]["items"][0]["returnStatus"] == "label_issued"


# --- returns -----------------------------------------------------------------

@pytest.mark.asyncio
async def test_return_inside_window_is_allowed_and_creates_rma():
    session = SessionContext.create()
    assert (await intercept_tool_call("ReturnRequestTool", _return(), session)).allowed
    result = await return_request.execute(_return())
    assert result["return"]["returnId"].startswith("RMA-")
    assert result["return"]["refundAmount"] == 129.99


@pytest.mark.asyncio
async def test_return_outside_window_is_denied_without_ticket():
    session = SessionContext.create()
    result = await intercept_tool_call("ReturnRequestTool", _return("ORD-1002", "SKU-KEYBOARD"), session)
    assert not result.allowed and not result.escalated
    payload = result.blocked_result.to_dict()
    assert payload["policy"] == "return_window"
    assert payload["exceptionReviewAvailable"] is True
    assert "45 days" in payload["error"]["description"]
    assert session.escalations == []


@pytest.mark.asyncio
async def test_final_sale_item_is_denied():
    result = await intercept_tool_call(
        "ReturnRequestTool", _return("ORD-2001", "SKU-GIFTCARD", customer="CUST-002"),
        SessionContext.create(),
    )
    assert result.blocked_result.to_dict()["policy"] == "final_sale"


@pytest.mark.asyncio
async def test_high_value_refund_is_escalated():
    session = SessionContext.create()
    result = await intercept_tool_call("ReturnRequestTool", _return("ORD-1003", "SKU-LAPTOP"), session)
    assert result.escalated
    ticket = session.escalations[0]
    assert ticket.context["category"] == "return"
    assert ticket.context["amount"] == 2399.00


@pytest.mark.asyncio
async def test_high_value_replacement_is_not_escalated():
    result = await intercept_tool_call(
        "ReturnRequestTool", _return("ORD-1003", "SKU-LAPTOP", resolution="replacement"),
        SessionContext.create(),
    )
    assert result.allowed


@pytest.mark.asyncio
async def test_return_of_undelivered_order_is_tool_error():
    result = await return_request.execute(_return("ORD-1004", "SKU-MONITOR"))
    assert result["success"] is False
    assert "in_transit" in result["error"]["description"]


@pytest.mark.asyncio
async def test_wrong_sku_error_lists_items_in_order():
    result = await return_request.execute(_return("ORD-1003", "SKU-HEADPHONES"))
    assert "SKU-LAPTOP" in result["error"]["description"]
    assert "SKU-SLEEVE" in result["error"]["description"]


@pytest.mark.asyncio
async def test_duplicate_return_is_rejected():
    await return_request.execute(_return())
    result = await return_request.execute(_return())
    assert result["success"] is False
    assert "already exists" in result["error"]["description"]


# --- billing disputes --------------------------------------------------------

@pytest.mark.asyncio
async def test_small_dispute_is_allowed_with_provisional_credit():
    session = SessionContext.create()
    assert (await intercept_tool_call("BillingDisputeTool", _dispute(), session)).allowed
    result = await billing_dispute.execute(_dispute())
    assert result["dispute"]["provisionalCredit"] == 45.50
    billing = await billing_account.execute(type("I", (), {"customerId": "CUST-001"})())
    assert any(d["invoiceId"] == "INV-2024-002" for d in billing["billing"]["disputes"])


@pytest.mark.asyncio
async def test_duplicate_charge_over_limit_is_escalated_to_billing():
    session = SessionContext.create()
    result = await intercept_tool_call(
        "BillingDisputeTool", _dispute("INV-2024-004", 499.00, "duplicate_charge"), session
    )
    assert result.escalated
    assert session.escalations[0].context["category"] == "billing_dispute"
    assert session.escalations[0].priority == "HIGH"


@pytest.mark.asyncio
async def test_unrecognized_charge_goes_to_security_as_critical():
    session = SessionContext.create()
    result = await intercept_tool_call(
        "BillingDisputeTool", _dispute(amount=20.00, reason="unrecognized_charge"), session
    )
    assert result.escalated
    assert session.escalations[0].context["category"] == "account_security"
    assert session.escalations[0].priority == "CRITICAL"


@pytest.mark.asyncio
async def test_old_invoice_dispute_is_denied():
    result = await intercept_tool_call(
        "BillingDisputeTool", _dispute("INV-2023-009", 50.00), SessionContext.create()
    )
    assert result.blocked_result.to_dict()["policy"] == "dispute_window"


@pytest.mark.asyncio
async def test_dispute_over_invoice_amount_is_tool_error():
    result = await billing_dispute.execute(_dispute(amount=300.00))
    assert result["success"] is False


@pytest.mark.asyncio
async def test_invoice_with_open_dispute_cannot_be_disputed_again():
    result = await billing_dispute.execute(
        _dispute("INV-2024-003", 20.00, customer="CUST-002")
    )
    assert "DISP-001" in result["error"]["description"]


# --- account issues ----------------------------------------------------------

@pytest.mark.asyncio
async def test_account_lookup_explains_suspension():
    result = await customer_account.execute(type("I", (), {"customerId": "CUST-002"})())
    assert result["account"]["status"] == "suspended"
    assert "Chargeback" in result["account"]["suspensionReason"]


@pytest.mark.asyncio
async def test_escalation_category_is_recorded_and_security_is_critical():
    result = await case_escalation.execute(CaseEscalationInput(
        category="account_security", reason="Customer reports login from unknown device",
        customerId="CUST-001", requestedAction="Lock account and reset credentials", context={},
    ))
    assert result["ticket"]["priority"] == "CRITICAL"
    assert result["ticket"]["context"]["category"] == "account_security"


def test_escalation_tool_requires_category():
    schema = next(t for t in TOOL_DEFINITIONS if t["name"] == "CaseEscalationTool")["input_schema"]
    assert "category" in schema["required"]


# --- Messages API orchestrator uses the same policy --------------------------

@pytest.mark.asyncio
async def test_orchestrator_returns_policy_denial_without_escalation():
    client = make_mock_client([
        make_response("tool_use", [make_tool_use_block(
            "ReturnRequestTool",
            {"customerId": "CUST-001", "orderId": "ORD-1002", "sku": "SKU-KEYBOARD",
             "reason": "no_longer_needed", "resolution": "refund"},
        )]),
        make_response("end_turn", [make_text_block("That order is outside the 30-day window.")]),
    ])
    session = SessionContext.create()
    result = await run("Return my keyboard", session=session, client=client)

    tool_result = session.messages[2]["content"][0]
    assert tool_result["is_error"] is True
    assert json.loads(tool_result["content"])["policy"] == "return_window"
    assert result.escalations == []
