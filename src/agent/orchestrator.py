from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Optional

import anthropic

from .config import ANTHROPIC_API_KEY, MAX_AGENT_STEPS, MODEL, SYSTEM_PROMPT
from .error_handler import (
    AgentError,
    MaxStepsExceeded,
    ToolValidationError,
    async_retry,
    classify_error,
)
from .interceptor import intercept_tool_call
from .models.tool_inputs import validate_tool_input
from .session import SessionContext
from .telemetry import emit_step_telemetry
from .tools import (
    billing_account,
    billing_dispute,
    case_escalation,
    customer_account,
    order_lookup,
    payment_execution,
    return_request,
)
from .tools.definitions import TOOL_DEFINITIONS

TOOL_MODULES = {
    "CustomerAccountLookup": customer_account,
    "BillingAccountLookup": billing_account,
    "PaymentExecutionTool": payment_execution,
    "CaseEscalationTool": case_escalation,
    "OrderLookup": order_lookup,
    "ReturnRequestTool": return_request,
    "BillingDisputeTool": billing_dispute,
}


@dataclass
class AgentResult:
    text: str
    session_id: str
    steps_taken: int
    escalations: list
    telemetry_records: list


def _extract_text(response) -> str:
    for block in response.content:
        if hasattr(block, "text"):
            return block.text
    return ""


async def _execute_single_tool(
    tool_use_block,
    session: SessionContext,
    agent_latency_ms: float,
    client,
) -> dict:
    tool_name = tool_use_block.name
    raw_input = tool_use_block.input
    tool_use_id = tool_use_block.id
    retry_count = 0
    error_category = None
    escalation_triggered = False
    tool_latency_ms = None

    try:
        try:
            validated_input = validate_tool_input(tool_name, raw_input)
        except Exception as exc:
            raise ToolValidationError(
                f"Invalid input for {tool_name}: {exc}"
            ) from exc

        tool_start = time.monotonic()

        interception = await intercept_tool_call(tool_name, validated_input, session)

        if not interception.allowed:
            tool_latency_ms = (time.monotonic() - tool_start) * 1000
            escalation_triggered = interception.escalated
            error_category = "business_rule"
            emit_step_telemetry(
                session_id=session.session_id,
                step=session.step,
                tool_name=tool_name,
                tool_latency_ms=tool_latency_ms,
                agent_latency_ms=agent_latency_ms,
                error_category=error_category,
                escalation_triggered=escalation_triggered,
            )
            return {
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": json.dumps(interception.blocked_result.to_dict()),
                "is_error": True,
            }

        tool_module = TOOL_MODULES.get(tool_name)
        if tool_module is None:
            raise ToolValidationError(f"Unknown tool: {tool_name}")
        executor = tool_module.execute

        max_retries_for_tool = 3
        try:
            result, retry_count = await async_retry(
                lambda: executor(validated_input),
                max_retries=max_retries_for_tool,
            )
        except AgentError:
            if tool_name == "PaymentExecutionTool":
                p = validated_input
                session.release_payment(p.customerId, p.destination, p.currency, p.amount)
            raise
        tool_latency_ms = (time.monotonic() - tool_start) * 1000
        session.total_tool_calls += 1

        emit_step_telemetry(
            session_id=session.session_id,
            step=session.step,
            tool_name=tool_name,
            tool_latency_ms=tool_latency_ms,
            agent_latency_ms=agent_latency_ms,
            retry_count=retry_count,
        )

        return {
            "type": "tool_result",
            "tool_use_id": tool_use_id,
            "content": json.dumps(result),
        }

    except AgentError as exc:
        if tool_latency_ms is None:
            tool_latency_ms = 0.0
        error_category = exc.category
        emit_step_telemetry(
            session_id=session.session_id,
            step=session.step,
            tool_name=tool_name,
            tool_latency_ms=tool_latency_ms,
            agent_latency_ms=agent_latency_ms,
            retry_count=retry_count,
            error_category=error_category,
            escalation_triggered=escalation_triggered,
        )
        return {
            "type": "tool_result",
            "tool_use_id": tool_use_id,
            "content": json.dumps(exc.to_dict()),
            "is_error": True,
        }


async def _process_tool_calls(
    content_blocks,
    session: SessionContext,
    agent_latency_ms: float,
    client,
) -> list:
    tool_use_blocks = [b for b in content_blocks if b.type == "tool_use"]

    tasks = [
        _execute_single_tool(block, session, agent_latency_ms, client)
        for block in tool_use_blocks
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    tool_results = []
    for block, result in zip(tool_use_blocks, results):
        if isinstance(result, Exception):
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps({
                    "success": False,
                    "error": {
                        "errorCategory": classify_error(result),
                        "isRetryable": False,
                        "description": str(result),
                    },
                }),
                "is_error": True,
            })
        else:
            tool_results.append(result)

    return tool_results


async def run(
    user_message: str,
    session: Optional[SessionContext] = None,
    client=None,
) -> AgentResult:
    if session is None:
        session = SessionContext.create()

    if client is None:
        client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

    session.messages.append({"role": "user", "content": user_message})
    telemetry_records = []

    while session.step < MAX_AGENT_STEPS:
        agent_start = time.monotonic()

        response, agent_retry_count = await async_retry(
            lambda: client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOL_DEFINITIONS,
                messages=session.messages,
            ),
        )

        agent_latency_ms = (time.monotonic() - agent_start) * 1000
        session.step += 1

        assistant_content = response.content
        session.messages.append({"role": "assistant", "content": assistant_content})

        if response.stop_reason == "end_turn":
            record = emit_step_telemetry(
                session_id=session.session_id,
                step=session.step,
                stop_reason="end_turn",
                agent_latency_ms=agent_latency_ms,
                retry_count=agent_retry_count,
            )
            telemetry_records.append(record)
            return AgentResult(
                text=_extract_text(response),
                session_id=session.session_id,
                steps_taken=session.step,
                escalations=[t.to_dict() for t in session.escalations],
                telemetry_records=[r.to_dict() for r in telemetry_records],
            )

        if response.stop_reason == "tool_use":
            record = emit_step_telemetry(
                session_id=session.session_id,
                step=session.step,
                stop_reason="tool_use",
                agent_latency_ms=agent_latency_ms,
                retry_count=agent_retry_count,
            )
            telemetry_records.append(record)

            tool_results = await _process_tool_calls(
                assistant_content, session, agent_latency_ms, client
            )
            session.messages.append({"role": "user", "content": tool_results})
            continue

        record = emit_step_telemetry(
            session_id=session.session_id,
            step=session.step,
            stop_reason=response.stop_reason,
            agent_latency_ms=agent_latency_ms,
        )
        telemetry_records.append(record)
        return AgentResult(
            text=_extract_text(response),
            session_id=session.session_id,
            steps_taken=session.step,
            escalations=[t.to_dict() for t in session.escalations],
            telemetry_records=[r.to_dict() for r in telemetry_records],
        )

    raise MaxStepsExceeded(
        f"Agent exceeded maximum of {MAX_AGENT_STEPS} steps without reaching end_turn"
    )
