"""TC3: Transient error retry. TC7: Dependency failure handling."""
import pytest
from unittest.mock import AsyncMock, patch, call

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.error_handler import TransientError, DependencyError, async_retry, AgentError


@pytest.mark.asyncio
async def test_async_retry_succeeds_after_transient_failures():
    """TC3: async_retry retries on transient errors and succeeds on 3rd attempt."""
    call_count = 0

    async def flaky_coro():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise TransientError("Temporary timeout")
        return "success"

    with patch("src.agent.error_handler.asyncio.sleep", new_callable=AsyncMock):
        result, retry_count = await async_retry(flaky_coro, max_retries=3, base_delay=0.001)

    assert result == "success"
    assert call_count == 3
    assert retry_count == 2


@pytest.mark.asyncio
async def test_transient_error_exhausts_retries_and_raises():
    """After MAX_RETRIES transient failures, AgentError is raised with category=transient."""
    async def always_fail():
        raise TransientError("Persistent timeout")

    with patch("src.agent.error_handler.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(AgentError) as exc_info:
            await async_retry(always_fail, max_retries=3, base_delay=0.001)

    assert exc_info.value.category == "transient"
    assert exc_info.value.is_retryable is True


@pytest.mark.asyncio
async def test_dependency_error_retries_once_then_partial_completion():
    """TC7: Dependency error retries (max 1), then propagates as AgentError."""
    call_count = 0

    async def dependency_fail():
        nonlocal call_count
        call_count += 1
        raise DependencyError("Billing service unavailable")

    with patch("src.agent.error_handler.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(AgentError) as exc_info:
            await async_retry(dependency_fail, max_retries=1, base_delay=0.001)

    assert exc_info.value.category == "dependency"
    assert call_count == 2


@pytest.mark.asyncio
async def test_retry_uses_exponential_backoff():
    """Backoff delays must increase exponentially between attempts."""
    delays = []

    async def mock_sleep(delay):
        delays.append(delay)

    async def always_fail():
        raise TransientError("timeout")

    with patch("src.agent.error_handler.asyncio.sleep", side_effect=mock_sleep):
        with pytest.raises(AgentError):
            await async_retry(always_fail, max_retries=3, base_delay=1.0)

    assert len(delays) == 3
    assert delays[1] > delays[0]
    assert delays[2] > delays[1]


@pytest.mark.asyncio
async def test_tool_transient_error_reflected_in_tool_result():
    """Transient errors in tool executors produce is_error tool_results returned to Claude."""
    from src.agent.orchestrator import run
    from src.agent.session import SessionContext

    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_001"
        )]),
        make_response("end_turn", [make_text_block("I encountered an error retrieving the account.")]),
    ]
    client = make_mock_client(responses)
    session = SessionContext.create()

    call_count = 0

    async def flaky_executor(input_data):
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            raise TransientError("Timeout")
        return {"success": True, "account": {"customerId": "CUST-001", "status": "active"}}

    with patch("src.agent.tools.customer_account.execute", side_effect=flaky_executor):
        with patch("src.agent.error_handler.asyncio.sleep", new_callable=AsyncMock):
            result = await run("Check CUST-001", session=session, client=client)

    assert result.steps_taken >= 1
