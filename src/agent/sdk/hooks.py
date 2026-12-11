"""PreToolUse hook enforcing tool order and refund policy in code.

Runs before lookup_order and process_refund, in this order:
1. Prerequisite: the customer_id must belong to a customer that get_customer
   returned in this session. Otherwise the call is denied and Claude is told
   to call get_customer first. Nothing else runs.
2. Policy (process_refund only): the shared interceptor refuses or escalates
   the refund. Escalations open their ticket here, so Claude gets the ticket
   ID back in the denial.

Both run in one callback so that a call refused at step 1 never reaches step 2.
"""
from __future__ import annotations

import json
from typing import Any

from claude_agent_sdk import HookContext, HookMatcher

from ..interceptor import GOVERNED_TOOLS, intercept_tool_call
from ..models.tool_inputs import INPUT_MODELS
from ..session import SessionContext
from ..telemetry import emit_step_telemetry
from .tools import SERVER_NAME, mcp_tool_name

_PREFIX = f"mcp__{SERVER_NAME}__"
REQUIRES_VERIFIED_CUSTOMER = ("lookup_order", "process_refund")
GUARDED_MATCHER = "|".join(mcp_tool_name(n) for n in REQUIRES_VERIFIED_CUSTOMER)


def _deny(payload: dict) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": json.dumps(payload),
        }
    }


def make_guard_hook(session: SessionContext, telemetry: list):
    async def guard_hook(
        input_data: dict[str, Any],
        tool_use_id: str | None,
        context: HookContext,
    ) -> dict[str, Any]:
        full_name = input_data.get("tool_name", "")
        name = full_name.removeprefix(_PREFIX)
        if not full_name.startswith(_PREFIX) or name not in REQUIRES_VERIFIED_CUSTOMER:
            return {}
        tool_input = input_data.get("tool_input") or {}

        customer_id = tool_input.get("customer_id")
        if customer_id not in session.verified_customers:
            telemetry.append(emit_step_telemetry(
                session_id=session.session_id, step=session.step, tool_name=name,
                tool_latency_ms=0.0, error_category="permission",
            ))
            return _deny({
                "success": False,
                "blocked": True,
                "error": {
                    "errorCategory": "permission",
                    "isRetryable": False,
                    "description": (
                        f"Customer {customer_id!r} has not been identified in this conversation. "
                        "Call get_customer with their customer ID or email first."
                    ),
                },
            })

        if name not in GOVERNED_TOOLS:
            return {}
        try:
            validated = INPUT_MODELS[name](**tool_input)
        except Exception:
            # Malformed input: let the tool handler return a validation error.
            return {}

        interception = await intercept_tool_call(name, validated, session)
        if interception.allowed:
            return {}

        telemetry.append(emit_step_telemetry(
            session_id=session.session_id, step=session.step, tool_name=name,
            tool_latency_ms=0.0, error_category="business_rule",
            escalation_triggered=interception.escalated,
        ))
        return _deny(interception.blocked_result.to_dict())

    return guard_hook


def build_hooks(session: SessionContext, telemetry: list) -> dict:
    return {
        "PreToolUse": [
            HookMatcher(
                matcher=GUARDED_MATCHER,
                hooks=[make_guard_hook(session, telemetry)],
                # If the check itself fails, block the call rather than let it through unchecked.
                on_failure="block",
            )
        ]
    }
