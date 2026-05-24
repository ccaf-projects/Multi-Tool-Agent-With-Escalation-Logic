"""TC2: Agent loop correctness. TC9: MAX_AGENT_STEPS infinite loop prevention."""
import pytest
from unittest.mock import patch

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.orchestrator import run
from src.agent.error_handler import MaxStepsExceeded
from src.agent.session import SessionContext


@pytest.mark.asyncio
async def test_loop_continues_on_tool_use_and_exits_on_end_turn():
    """tool_use stop_reason loops; end_turn exits immediately."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_001"
        )]),
        make_response("tool_use", [make_tool_use_block(
            "BillingAccountLookup", {"customerId": "CUST-001"}, "tu_002"
        )]),
        make_response("end_turn", [make_text_block("Here is your account and billing summary.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    result = await run("Show account and billing for CUST-001", session=session, client=client)

    assert result.steps_taken == 3
    assert "summary" in result.text or result.steps_taken == 3
    assert client.messages.create.call_count == 3


@pytest.mark.asyncio
async def test_end_turn_exits_without_extra_claude_calls():
    """end_turn on first response must not make additional Claude calls."""
    responses = [
        make_response("end_turn", [make_text_block("I can answer that directly.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    result = await run("What is 2 + 2?", session=session, client=client)

    assert result.steps_taken == 1
    assert client.messages.create.call_count == 1


@pytest.mark.asyncio
async def test_max_agent_steps_raises_exception():
    """TC9: Agent must raise MaxStepsExceeded after MAX_AGENT_STEPS iterations."""
    always_tool_use = make_response("tool_use", [make_tool_use_block(
        "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_loop"
    )])

    client = make_mock_client([always_tool_use] * 20)

    with patch("src.agent.orchestrator.MAX_AGENT_STEPS", 3):
        session = SessionContext.create()
        with pytest.raises(MaxStepsExceeded):
            await run("Keep checking forever", session=session, client=client)

    assert session.step == 3


@pytest.mark.asyncio
async def test_messages_alternate_user_assistant():
    """Conversation messages must alternate user/assistant correctly."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_001"
        )]),
        make_response("end_turn", [make_text_block("Done.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    await run("Check CUST-001 account", session=session, client=client)

    messages = session.messages
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[2]["role"] == "user"
