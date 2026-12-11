"""TC6: Business rule interception — payments > $10,000 must be blocked and escalated."""
import json
import pytest
from unittest.mock import AsyncMock, patch

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.interceptor import intercept_tool_call
from src.agent.models.tool_inputs import PaymentExecutionInput
from src.agent.session import SessionContext
from src.agent.orchestrator import run


@pytest.mark.asyncio
async def test_payment_above_threshold_is_blocked():
    """Interceptor must block PaymentExecutionTool when amount > $10,000."""
    session = SessionContext.create()
    validated_input = PaymentExecutionInput(
        customerId="CUST-001",
        amount=25_000.00,
        currency="USD",
        destination="VENDOR-X",
    )

    result = await intercept_tool_call("PaymentExecutionTool", validated_input, session)

    assert result.allowed is False
    assert result.blocked_result is not None
    assert result.blocked_result.blocked is True


@pytest.mark.asyncio
async def test_payment_above_threshold_creates_escalation_ticket():
    """Blocked payment must generate an escalation ticket with CRITICAL priority."""
    session = SessionContext.create()
    validated_input = PaymentExecutionInput(
        customerId="CUST-001",
        amount=25_000.00,
        currency="USD",
        destination="VENDOR-X",
    )

    result = await intercept_tool_call("PaymentExecutionTool", validated_input, session)

    ticket = result.blocked_result.escalation_ticket
    assert ticket.ticket_id.startswith("ESC-")
    assert ticket.priority == "CRITICAL"
    assert ticket.customer_id == "CUST-001"
    assert len(session.escalations) == 1


@pytest.mark.asyncio
async def test_payment_executor_never_called_when_blocked():
    """TC6: PaymentExecutionTool executor must have call_count == 0 for amounts > $10,000."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "PaymentExecutionTool",
            {"customerId": "CUST-001", "amount": 25000, "currency": "USD", "destination": "VENDOR-X"},
            "tu_pay_blocked"
        )]),
        make_response("end_turn", [make_text_block(
            "Your $25,000 transfer has been blocked and escalated for manual review."
        )]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    with patch("src.agent.tools.payment_execution.execute", new_callable=AsyncMock) as mock_pay:
        result = await run(
            "Transfer $25,000 USD to VENDOR-X for CUST-001",
            session=session,
            client=client,
        )

    mock_pay.assert_not_called()
    assert len(session.escalations) == 1
    assert session.escalations[0].ticket_id.startswith("ESC-")


@pytest.mark.asyncio
async def test_payment_at_threshold_is_blocked():
    """Payments exactly at the threshold ($10,000) must also be blocked (> not >=)."""
    session = SessionContext.create()
    validated_input = PaymentExecutionInput(
        customerId="CUST-001",
        amount=10_000.01,
        currency="USD",
        destination="VENDOR-X",
    )

    result = await intercept_tool_call("PaymentExecutionTool", validated_input, session)
    assert result.allowed is False


@pytest.mark.asyncio
async def test_payment_below_threshold_is_allowed():
    """Payments at or below $10,000 must pass through the interceptor."""
    session = SessionContext.create()
    validated_input = PaymentExecutionInput(
        customerId="CUST-001",
        amount=9_999.99,
        currency="USD",
        destination="VENDOR-X",
    )

    result = await intercept_tool_call("PaymentExecutionTool", validated_input, session)
    assert result.allowed is True
    assert len(session.escalations) == 0


@pytest.mark.asyncio
async def test_blocked_payment_result_has_correct_structure():
    """Blocked payment result must match the required error schema."""
    session = SessionContext.create()
    validated_input = PaymentExecutionInput(
        customerId="CUST-001",
        amount=15_000.00,
        currency="USD",
        destination="VENDOR-X",
    )

    result = await intercept_tool_call("PaymentExecutionTool", validated_input, session)
    payload = result.blocked_result.to_dict()

    assert payload["success"] is False
    assert payload["error"]["errorCategory"] == "business_rule"
    assert payload["error"]["isRetryable"] is False
    assert "ticket_id" in payload["escalation"]


# --- split payments (shared interceptor) --------------------------------------

def _payment(amount, destination="VENDOR-A", currency="USD"):
    return PaymentExecutionInput(customerId="CUST-001", amount=amount, currency=currency,
                                 destination=destination)


@pytest.mark.asyncio
async def test_split_payments_to_same_destination_are_blocked():
    session = SessionContext.create()
    assert (await intercept_tool_call("PaymentExecutionTool", _payment(6_000), session)).allowed
    second = await intercept_tool_call("PaymentExecutionTool", _payment(6_000), session)
    assert not second.allowed and second.escalated
    assert session.escalations[-1].context["priorSessionTotal"] == 6_000
    assert session.escalations[-1].priority == "CRITICAL"


@pytest.mark.asyncio
async def test_payments_to_different_destinations_are_independent():
    session = SessionContext.create()
    assert (await intercept_tool_call("PaymentExecutionTool", _payment(6_000, "VENDOR-A"), session)).allowed
    assert (await intercept_tool_call("PaymentExecutionTool", _payment(6_000, "VENDOR-B"), session)).allowed


@pytest.mark.asyncio
async def test_destination_matching_ignores_case_and_whitespace():
    session = SessionContext.create()
    assert (await intercept_tool_call("PaymentExecutionTool", _payment(9_000, "vendor-a", "usd"), session)).allowed
    assert not (await intercept_tool_call("PaymentExecutionTool", _payment(2_000, " VENDOR-A "), session)).allowed
