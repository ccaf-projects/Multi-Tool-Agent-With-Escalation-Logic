"""Pre-execution business rules, shared by the Messages API orchestrator and
the Agent SDK PreToolUse hook. Nothing here depends on the model following
its prompt.

Two outcomes besides "allowed":
- escalate: the request is valid but needs a human (amount over a limit,
  possible fraud). A ticket is opened now; the action is pending review.
- deny: the request is outside policy (window expired, final sale). No ticket;
  the agent explains and may escalate as an exception if the customer asks.
"""
from datetime import date

from .config import (
    DISPUTE_AUTO_CREDIT_LIMIT,
    DISPUTE_WINDOW_DAYS,
    PAYMENT_ESCALATION_LIMIT,
    REFUND_AUTO_APPROVE_LIMIT,
    RETURN_WINDOW_DAYS,
)
from .models.tool_inputs import (
    BillingDisputeInput,
    CaseEscalationInput,
    PaymentExecutionInput,
    ProcessRefundInput,
    ReturnRequestInput,
)
from .models.tool_outputs import BlockedOperationResult, InterceptionResult, PolicyDenialResult
from .tools.case_escalation import execute as execute_case_escalation
from .tools.mock_data import MOCK_ORDERS, find_invoice, find_item

ALLOWED = InterceptionResult(allowed=True)


async def _escalate(session, *, category, reason, customer_id, action, context, instruction):
    result = await execute_case_escalation(CaseEscalationInput(
        reason=reason, customerId=customer_id, requestedAction=action,
        context=context, category=category,
    ))
    session.record_escalation(result["ticket"])
    ticket = session.escalations[-1]
    return InterceptionResult(allowed=False, blocked_result=BlockedOperationResult(
        reason=f"{reason}. Escalation ticket {ticket.ticket_id} has been created. {instruction}",
        escalation_ticket=ticket,
    ))


def _deny(policy: str, reason: str) -> InterceptionResult:
    return InterceptionResult(allowed=False, blocked_result=PolicyDenialResult(
        reason=f"{reason}. Explain this to the customer. If they ask for an exception, "
               "escalate with category 'policy_exception'.",
        policy=policy,
    ))


async def _check_payment(p: PaymentExecutionInput, session) -> InterceptionResult:
    """Block payments over the limit, per payment or in total to one destination."""
    prior = session.payment_total(p.customerId, p.destination, p.currency)
    cumulative = prior + p.amount
    if p.amount <= PAYMENT_ESCALATION_LIMIT and cumulative <= PAYMENT_ESCALATION_LIMIT:
        # Reserve now so parallel calls are counted; callers release on failure.
        session.reserve_payment(p.customerId, p.destination, p.currency, p.amount)
        return ALLOWED

    split = p.amount <= PAYMENT_ESCALATION_LIMIT
    if split:
        reason = (
            f"Payment of {p.amount} {p.currency} to {p.destination} would bring this "
            f"session's total to {cumulative:,.2f} {p.currency}, exceeding the automated "
            f"approval threshold of ${PAYMENT_ESCALATION_LIMIT:,.0f}"
        )
    else:
        reason = (
            f"Payment of {p.amount} {p.currency} exceeds "
            f"automated approval threshold of ${PAYMENT_ESCALATION_LIMIT:,.0f}"
        )
    return await _escalate(
        session, category="payment", reason=reason, customer_id=p.customerId,
        action=f"Transfer {p.currency} {p.amount:,.2f} to {p.destination}",
        context={
            "amount": cumulative if split else p.amount,
            "requestedAmount": p.amount,
            "priorSessionTotal": prior,
            "currency": p.currency,
            "destination": p.destination,
            "threshold": PAYMENT_ESCALATION_LIMIT,
        },
        instruction="Do not retry or split this payment; tell the customer it is pending review.",
    )


def _order_window_denial(order: dict, item: dict, order_id: str, sku: str):
    if item["finalSale"]:
        return _deny("final_sale", f"{item['name']} ({sku}) was a final-sale item and cannot be returned")
    age = (date.today() - date.fromisoformat(order["deliveredAt"])).days
    if age > RETURN_WINDOW_DAYS:
        return _deny(
            "return_window",
            f"Order {order_id} was delivered {age} days ago; returns are accepted within "
            f"{RETURN_WINDOW_DAYS} days of delivery",
        )
    return None


def _governed_order_item(customer_id: str, order_id: str, sku: str):
    """The (order, item) the rules apply to, or None if the tool should report the problem."""
    order = MOCK_ORDERS.get(order_id)
    item = find_item(order, sku) if order else None
    if not order or not item or order["customerId"] != customer_id or not order.get("deliveredAt"):
        return None
    return order, item


async def _order_refund_rules(session, *, customer_id, order_id, sku, refund_amount, reason, order, item):
    denial = _order_window_denial(order, item, order_id, sku)
    if denial:
        return denial
    if refund_amount > REFUND_AUTO_APPROVE_LIMIT:
        return await _escalate(
            session, category="return",
            reason=(f"Refund of {refund_amount:,.2f} for {item['name']} exceeds the "
                    f"${REFUND_AUTO_APPROVE_LIMIT:,.0f} automatic refund limit"),
            customer_id=customer_id,
            action=f"Return {sku} from {order_id} for refund ({reason})",
            context={"amount": refund_amount, "orderId": order_id, "sku": sku,
                     "returnReason": reason, "threshold": REFUND_AUTO_APPROVE_LIMIT},
            instruction="Do not retry; tell the customer a specialist will approve the refund.",
        )
    return ALLOWED


async def _charge_rules(session, *, customer_id, invoice_id, amount, reason, description, invoice):
    age = (date.today() - date.fromisoformat(invoice["date"])).days
    if age > DISPUTE_WINDOW_DAYS:
        return _deny(
            "dispute_window",
            f"Invoice {invoice_id} is {age} days old; charges can be disputed or refunded within "
            f"{DISPUTE_WINDOW_DAYS} days",
        )
    context = {"amount": amount, "invoiceId": invoice_id, "invoiceAmount": invoice["amount"],
               "disputeReason": reason, "customerDescription": description}
    if reason == "unrecognized_charge":
        return await _escalate(
            session, category="account_security",
            reason=f"Customer does not recognise charge {invoice_id}; possible unauthorised use",
            customer_id=customer_id, action=f"Investigate and refund {invoice_id}",
            context=context,
            instruction=("Tell the customer the security team will contact them, and do not "
                         "discuss account details beyond what they already provided."),
        )
    if amount > DISPUTE_AUTO_CREDIT_LIMIT:
        return await _escalate(
            session, category="billing_dispute",
            reason=(f"Claim of {amount:,.2f} on {invoice_id} exceeds the "
                    f"${DISPUTE_AUTO_CREDIT_LIMIT:,.0f} automatic credit limit"),
            customer_id=customer_id,
            action=f"Review charge {invoice_id} ({reason})",
            context=context,
            instruction="Do not retry; tell the customer the billing team will review it.",
        )
    return ALLOWED


async def _check_return(r: ReturnRequestInput, session) -> InterceptionResult:
    found = _governed_order_item(r.customerId, r.orderId, r.sku)
    if not found:
        return ALLOWED  # the tool reports these as validation/permission errors
    order, item = found
    if r.resolution == "replacement":
        return _order_window_denial(order, item, r.orderId, r.sku) or ALLOWED
    return await _order_refund_rules(
        session, customer_id=r.customerId, order_id=r.orderId, sku=r.sku,
        refund_amount=item["price"], reason=r.reason, order=order, item=item,
    )


async def _check_dispute(d: BillingDisputeInput, session) -> InterceptionResult:
    invoice = find_invoice(d.customerId, d.invoiceId)
    if not invoice:
        return ALLOWED  # the tool reports it
    return await _charge_rules(
        session, customer_id=d.customerId, invoice_id=d.invoiceId, amount=d.disputedAmount,
        reason=d.reason, description=d.description, invoice=invoice,
    )


async def _check_refund(r: ProcessRefundInput, session) -> InterceptionResult:
    """process_refund: order refunds follow the return rules, charge refunds the dispute rules."""
    if r.target == "order":
        found = _governed_order_item(r.customer_id, r.order_id, r.sku)
        if not found:
            return ALLOWED
        order, item = found
        if r.amount is not None and r.amount > item["price"]:
            return ALLOWED  # the tool rejects amounts above the item price
        return await _order_refund_rules(
            session, customer_id=r.customer_id, order_id=r.order_id, sku=r.sku,
            refund_amount=r.amount if r.amount is not None else item["price"],
            reason=r.reason, order=order, item=item,
        )
    invoice = find_invoice(r.customer_id, r.invoice_id)
    if not invoice or r.amount > invoice["amount"]:
        return ALLOWED
    return await _charge_rules(
        session, customer_id=r.customer_id, invoice_id=r.invoice_id, amount=r.amount,
        reason=r.reason, description=r.description, invoice=invoice,
    )


_CHECKS = {
    "PaymentExecutionTool": _check_payment,
    "ReturnRequestTool": _check_return,
    "BillingDisputeTool": _check_dispute,
    "process_refund": _check_refund,
}
GOVERNED_TOOLS = tuple(_CHECKS)


async def intercept_tool_call(tool_name: str, validated_input, session) -> InterceptionResult:
    check = _CHECKS.get(tool_name)
    return await check(validated_input, session) if check else ALLOWED
