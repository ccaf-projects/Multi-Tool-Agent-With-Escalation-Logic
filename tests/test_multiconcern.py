"""TC8: Multi-concern request — decomposition, parallel execution, and unified synthesis."""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, call

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.orchestrator import run, _process_tool_calls
from src.agent.session import SessionContext


def make_multi_tool_response(*tool_calls):
    """Build a tool_use response with multiple simultaneous tool_use blocks."""
    blocks = [
        make_tool_use_block(name, inp, tid)
        for name, inp, tid in tool_calls
    ]
    return make_response("tool_use", blocks)


@pytest.mark.asyncio
async def test_three_concerns_dispatched_concurrently():
    """TC8: Multiple tool_use blocks in one response are processed concurrently via gather."""
    multi_resp = make_multi_tool_response(
        ("BillingAccountLookup", {"customerId": "CUST-001"}, "tu_billing"),
        ("CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_account"),
        ("PaymentExecutionTool", {"customerId": "CUST-001", "amount": 500, "currency": "USD", "destination": "VENDOR-A"}, "tu_payment"),
    )
    responses = [
        multi_resp,
        make_response("end_turn", [make_text_block(
            "1. Billing: Outstanding balance $245.50.\n"
            "2. Account: Active on Professional plan.\n"
            "3. Payment: $500 transferred successfully."
        )]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    gather_calls = []
    original_gather = __import__("asyncio").gather

    async def tracked_gather(*coros, **kwargs):
        gather_calls.append(len(coros))
        return await original_gather(*coros, **kwargs)

    with patch("src.agent.orchestrator.asyncio.gather", side_effect=tracked_gather):
        result = await run(
            "My account shows the wrong billing amount, my subscription seems inactive, "
            "and I need to transfer $500 to VENDOR-A for CUST-001.",
            session=session,
            client=client,
        )

    assert any(n >= 2 for n in gather_calls), "asyncio.gather must be used for concurrent tool dispatch"
    assert result.steps_taken >= 1


@pytest.mark.asyncio
async def test_all_tool_results_in_single_user_message():
    """All tool results from a multi-concern response must appear in one user message."""
    multi_resp = make_multi_tool_response(
        ("CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_acct"),
        ("BillingAccountLookup", {"customerId": "CUST-001"}, "tu_bill"),
    )
    responses = [
        multi_resp,
        make_response("end_turn", [make_text_block("Summary: account active, balance $245.50.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    await run("Check account and billing for CUST-001", session=session, client=client)

    user_messages = [m for m in session.messages if m["role"] == "user"]
    tool_result_messages = [
        m for m in user_messages
        if isinstance(m["content"], list) and any(
            isinstance(item, dict) and item.get("type") == "tool_result"
            for item in m["content"]
        )
    ]
    assert len(tool_result_messages) == 1, "All tool results must be in a single user message"
    assert len(tool_result_messages[0]["content"]) == 2


@pytest.mark.asyncio
async def test_multi_concern_with_blocked_payment():
    """Multi-concern with high-value payment: billing and account succeed; payment escalated."""
    multi_resp = make_multi_tool_response(
        ("BillingAccountLookup", {"customerId": "CUST-001"}, "tu_billing"),
        ("CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_account"),
        ("PaymentExecutionTool", {
            "customerId": "CUST-001", "amount": 15000, "currency": "USD", "destination": "VENDOR-B"
        }, "tu_blocked_pay"),
    )
    responses = [
        multi_resp,
        make_response("end_turn", [make_text_block(
            "1. Billing resolved.\n2. Subscription inactive due to renewal failure.\n"
            "3. $15,000 transfer blocked — escalation ticket created."
        )]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    with patch("src.agent.tools.payment_execution.execute", new_callable=AsyncMock) as mock_pay:
        result = await run(
            "Wrong billing amount, inactive subscription, and need $15,000 transfer for CUST-001.",
            session=session,
            client=client,
        )

    mock_pay.assert_not_called()
    assert len(session.escalations) == 1
    assert result.steps_taken >= 1
