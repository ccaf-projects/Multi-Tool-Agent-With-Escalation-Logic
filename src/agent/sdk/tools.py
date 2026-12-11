"""Custom MCP server "backend" giving the agent access to the CRM, order and
payments systems through four tools: get_customer, lookup_order,
process_refund and escalate_to_human.

The server runs in-process (Agent SDK `create_sdk_mcp_server`). Handlers
validate input with Pydantic, call the backend with the shared retry policy,
and return structured results; failures come back to Claude as `is_error`
results instead of raising.
"""
from __future__ import annotations

import json
import time
from typing import Any

from claude_agent_sdk import ToolAnnotations, create_sdk_mcp_server, tool

from .. import backend
from ..error_handler import AgentError, async_retry
from ..models.tool_inputs import INPUT_MODELS
from ..session import SessionContext
from ..telemetry import emit_step_telemetry
from .definitions import BACKEND_TOOL_DEFINITIONS

SERVER_NAME = "backend"

_ANNOTATIONS = {
    "get_customer": ToolAnnotations(readOnlyHint=True),
    "lookup_order": ToolAnnotations(readOnlyHint=True),
    "process_refund": ToolAnnotations(destructiveHint=True, idempotentHint=False),
    "escalate_to_human": ToolAnnotations(destructiveHint=False, idempotentHint=False),
}


def mcp_tool_name(name: str) -> str:
    """Name Claude sees for a tool served by this MCP server."""
    return f"mcp__{SERVER_NAME}__{name}"


def _result(payload: dict, is_error: bool = False) -> dict:
    out: dict[str, Any] = {"content": [{"type": "text", "text": json.dumps(payload)}]}
    if is_error:
        out["is_error"] = True
    return out


def _call_backend(name: str, data, session: SessionContext):
    if name == "get_customer":
        return backend.get_customer(data)
    if name == "lookup_order":
        return backend.lookup_order(data)
    if name == "process_refund":
        return backend.process_refund(data)
    if name == "escalate_to_human":
        return backend.escalate_to_human(
            data, customer_verified=data.customer_id in session.verified_customers
        )
    raise AgentError("validation", f"Unknown tool: {name}")


def _make_handler(name: str, session: SessionContext, telemetry: list):
    model_cls = INPUT_MODELS[name]

    async def handler(args: dict) -> dict:
        start = time.monotonic()
        retry_count = 0
        try:
            try:
                data = model_cls(**args)
            except Exception as exc:  # pydantic.ValidationError and bad kwargs
                raise AgentError("validation", f"Invalid input for {name}: {exc}") from exc

            result, retry_count = await async_retry(lambda: _call_backend(name, data, session))
            session.total_tool_calls += 1
            if result.get("success"):
                if name == "get_customer":
                    session.verified_customers.add(result["customer"]["customerId"])
                elif name == "escalate_to_human":
                    session.record_escalation(result["ticket"])

            telemetry.append(emit_step_telemetry(
                session_id=session.session_id,
                step=session.step,
                tool_name=name,
                tool_latency_ms=(time.monotonic() - start) * 1000,
                retry_count=retry_count,
                escalation_triggered=name == "escalate_to_human" and bool(result.get("success")),
            ))
            return _result(result, is_error=not result.get("success", True))

        except AgentError as exc:
            telemetry.append(emit_step_telemetry(
                session_id=session.session_id,
                step=session.step,
                tool_name=name,
                tool_latency_ms=(time.monotonic() - start) * 1000,
                retry_count=retry_count,
                error_category=exc.category,
            ))
            return _result(exc.to_dict(), is_error=True)

    return handler


def build_backend_tools(session: SessionContext, telemetry: list) -> list:
    """The four tools as SdkMcpTool objects. Handlers close over this run's session."""
    return [
        tool(d["name"], d["description"], d["input_schema"], annotations=_ANNOTATIONS[d["name"]])(
            _make_handler(d["name"], session, telemetry)
        )
        for d in BACKEND_TOOL_DEFINITIONS
    ]


def build_backend_server(session: SessionContext, telemetry: list):
    """In-process MCP server for one agent run."""
    return create_sdk_mcp_server(
        name=SERVER_NAME, version="1.0.0", tools=build_backend_tools(session, telemetry)
    )


ALLOWED_TOOLS = [mcp_tool_name(d["name"]) for d in BACKEND_TOOL_DEFINITIONS]
