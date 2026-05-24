#!/usr/bin/env python3
"""Demonstrates all 5 error categories with failure injection."""
import asyncio
import json
import sys
import os
from unittest.mock import patch, AsyncMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent.error_handler import (
    TransientError, DependencyError, ToolValidationError, async_retry,
    AgentError,
)
from src.agent.error_handler import PermissionError as AgentPermissionError
from src.agent.interceptor import intercept_tool_call
from src.agent.models.tool_inputs import PaymentExecutionInput
from src.agent.session import SessionContext


def separator(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


async def demo_transient_retry():
    separator("TRANSIENT ERROR: Retry with exponential backoff")
    call_count = 0

    async def flaky():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise TransientError(f"Timeout (attempt {call_count})")
        return {"success": True, "data": "Retrieved after retry"}

    with patch("src.agent.error_handler.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        result, retry_count = await async_retry(flaky, max_retries=3, base_delay=0.001)

    print(f"Result: {json.dumps(result, indent=2)}")
    print(f"Attempts made: {call_count}")
    print(f"Retries used: {retry_count}")
    print(f"Backoff calls: {mock_sleep.call_count}")


async def demo_validation_error():
    separator("VALIDATION ERROR: Missing required field")
    from src.agent.models.tool_inputs import validate_tool_input
    try:
        validate_tool_input("CustomerAccountLookup", {})
    except Exception as e:
        error = ToolValidationError(str(e))
        print(f"Error schema: {json.dumps(error.to_dict(), indent=2)}")
        print(f"Retryable: {error.is_retryable}")


async def demo_permission_error():
    separator("PERMISSION ERROR: Access denied, no retry")
    err = AgentPermissionError("Account CUST-VIP requires elevated privileges")
    print(f"Error schema: {json.dumps(err.to_dict(), indent=2)}")
    print(f"Retryable: {err.is_retryable}")


async def demo_business_rule():
    separator("BUSINESS RULE: Payment $25,000 → Blocked + Escalated")
    session = SessionContext.create()
    validated = PaymentExecutionInput(
        customerId="CUST-001",
        amount=25_000.00,
        currency="USD",
        destination="VENDOR-X",
    )
    result = await intercept_tool_call("PaymentExecutionTool", validated, session)
    print(f"Allowed: {result.allowed}")
    print(f"Blocked result: {json.dumps(result.blocked_result.to_dict(), indent=2)}")
    print(f"Session escalations: {len(session.escalations)}")


async def demo_dependency_error():
    separator("DEPENDENCY ERROR: Downstream service unavailable")
    call_count = 0

    async def unavailable_service():
        nonlocal call_count
        call_count += 1
        raise DependencyError("Billing ERP unavailable — connection refused")

    with patch("src.agent.error_handler.asyncio.sleep", new_callable=AsyncMock):
        try:
            await async_retry(unavailable_service, max_retries=1, base_delay=0.001)
        except Exception as e:
            print(f"Error category: {e.category}")
            print(f"Attempts made: {call_count} (1 initial + 1 retry)")
            print(f"Error schema: {json.dumps(e.to_dict(), indent=2)}")


async def main():
    print("\n=== Failure Injection Demo — All 5 Error Categories ===")

    await demo_transient_retry()
    await demo_validation_error()
    await demo_permission_error()
    await demo_business_rule()
    await demo_dependency_error()

    print(f"\n{'='*60}")
    print("  All failure scenarios demonstrated successfully.")
    print('='*60)


if __name__ == "__main__":
    asyncio.run(main())
