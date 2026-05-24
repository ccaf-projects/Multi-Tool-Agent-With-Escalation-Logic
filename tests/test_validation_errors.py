"""TC4: Validation error handling — missing/invalid inputs."""
import json
import pytest
from unittest.mock import AsyncMock, patch

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.models.tool_inputs import validate_tool_input
from src.agent.error_handler import ToolValidationError
from src.agent.orchestrator import run
from src.agent.session import SessionContext


def test_validate_missing_customer_id_raises():
    """Pydantic must reject empty customerId."""
    with pytest.raises(Exception):
        validate_tool_input("CustomerAccountLookup", {})


def test_validate_invalid_payment_amount():
    """Negative or zero amounts must be rejected."""
    with pytest.raises(Exception):
        validate_tool_input("PaymentExecutionTool", {
            "customerId": "CUST-001",
            "amount": -100,
            "currency": "USD",
            "destination": "VENDOR-X",
        })


def test_validate_invalid_currency_code():
    """Currency code must be exactly 3 characters."""
    with pytest.raises(Exception):
        validate_tool_input("PaymentExecutionTool", {
            "customerId": "CUST-001",
            "amount": 100,
            "currency": "US",
            "destination": "VENDOR-X",
        })


@pytest.mark.asyncio
async def test_validation_error_produces_is_error_tool_result():
    """TC4: Missing customerId in tool call produces is_error=True tool_result sent to Claude."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {}, "tu_validation"
        )]),
        make_response("end_turn", [make_text_block(
            "I couldn't complete the lookup because the customer ID was missing."
        )]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    result = await run("Look up the customer", session=session, client=client)

    assert result.steps_taken >= 1
    second_call_messages = client.messages.create.call_args_list[1]
    messages_arg = second_call_messages.kwargs.get("messages") or second_call_messages.args[0]
    last_user_message = next(
        m for m in reversed(messages_arg) if m["role"] == "user"
    )
    content = last_user_message["content"]
    if isinstance(content, list):
        has_error = any(
            item.get("is_error") for item in content if isinstance(item, dict)
        )
        assert has_error, "Expected is_error=True in validation failure tool_result"


@pytest.mark.asyncio
async def test_validation_error_does_not_retry():
    """Validation errors must not trigger any retry attempts."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "PaymentExecutionTool",
            {"customerId": "CUST-001", "amount": 0, "currency": "USD", "destination": "X"},
            "tu_bad_amount"
        )]),
        make_response("end_turn", [make_text_block("The amount must be greater than zero.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    with patch("src.agent.tools.payment_execution.execute", new_callable=AsyncMock) as mock_exec:
        await run("Pay $0", session=session, client=client)

    mock_exec.assert_not_called()
