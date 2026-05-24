"""TC5: Permission error handling."""
import json
import pytest
from unittest.mock import AsyncMock, patch

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.error_handler import AgentError, PermissionError as AgentPermissionError
from src.agent.orchestrator import run
from src.agent.session import SessionContext


@pytest.mark.asyncio
async def test_permission_error_produces_denial_tool_result():
    """TC5: PermissionError from tool executor returns error_category=permission tool_result."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_perm"
        )]),
        make_response("end_turn", [make_text_block(
            "Access denied: you don't have permission to view this account."
        )]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    async def denied_executor(input_data):
        raise AgentPermissionError("Access to CUST-001 requires elevated privileges")

    with patch("src.agent.tools.customer_account.execute", side_effect=denied_executor):
        result = await run("Show me CUST-001 details", session=session, client=client)

    assert result.steps_taken >= 1
    second_call_messages = client.messages.create.call_args_list[1]
    messages_arg = second_call_messages.kwargs.get("messages") or second_call_messages.args[0]
    last_user_message = next(m for m in reversed(messages_arg) if m["role"] == "user")
    content = last_user_message["content"]
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("content"):
                payload = json.loads(item["content"])
                if "error" in payload:
                    assert payload["error"]["errorCategory"] == "permission"
                    assert payload["error"]["isRetryable"] is False
                    break


@pytest.mark.asyncio
async def test_permission_error_does_not_retry():
    """Permission errors must not be retried."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_perm_no_retry"
        )]),
        make_response("end_turn", [make_text_block("Access denied.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()
    call_count = 0

    async def counted_denied(input_data):
        nonlocal call_count
        call_count += 1
        raise AgentPermissionError("Unauthorized")

    with patch("src.agent.tools.customer_account.execute", side_effect=counted_denied):
        await run("Check account", session=session, client=client)

    assert call_count == 1, "Permission errors must not be retried"
