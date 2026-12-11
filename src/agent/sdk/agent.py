"""Customer support resolution agent on the Claude Agent SDK.

The SDK runs the agent loop (model calls, tool dispatch, parallel tool use,
turn limits). This module supplies the tools, the policy hook and the options,
and turns the SDK's messages into an SdkAgentResult.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultError,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

from ..config import (
    AGENT_SDK_EFFORT,
    AGENT_SDK_MAX_BUDGET_USD,
    AGENT_SDK_MODEL,
    AGENT_SDK_SYSTEM_PROMPT,
    MAX_AGENT_STEPS,
)
from ..error_handler import AgentError, MaxStepsExceeded
from ..session import SessionContext
from ..telemetry import emit_step_telemetry
from .hooks import build_hooks
from .tools import ALLOWED_TOOLS, SERVER_NAME, build_backend_server


@dataclass
class SdkAgentResult:
    text: str
    session_id: str          # our SessionContext id (telemetry key)
    sdk_session_id: str      # Agent SDK session id (pass as `resume` to continue)
    steps_taken: int
    escalations: list
    telemetry_records: list
    total_cost_usd: Optional[float] = None
    usage: dict = field(default_factory=dict)
    # This run's turns: {role: user|assistant|tool_call|tool_result, content, name?}
    transcript: list = field(default_factory=list)
    models: list = field(default_factory=list)   # models that served this run


def build_options(session: SessionContext, telemetry: list, **overrides) -> ClaudeAgentOptions:
    opts = dict(
        model=AGENT_SDK_MODEL,
        effort=AGENT_SDK_EFFORT,
        system_prompt=AGENT_SDK_SYSTEM_PROMPT,
        mcp_servers={SERVER_NAME: build_backend_server(session, telemetry)},
        strict_mcp_config=True,        # only the backend server: no other MCP servers or claude.ai connectors
        tools=[],                      # no built-in Claude Code tools (Bash, Read, ...)
        allowed_tools=ALLOWED_TOOLS,   # backend tools run without permission prompts
        hooks=build_hooks(session, telemetry),
        max_turns=MAX_AGENT_STEPS,
        max_budget_usd=AGENT_SDK_MAX_BUDGET_USD,
        setting_sources=[],            # ignore ~/.claude and project settings/hooks
    )
    opts.update(overrides)
    return ClaudeAgentOptions(**opts)


async def run(
    user_message: str,
    session: Optional[SessionContext] = None,
    **option_overrides,
) -> SdkAgentResult:
    """Run one customer request to completion.

    To continue a conversation, pass the same `session` and
    `resume=<previous result.sdk_session_id>`.
    """
    session = session or SessionContext.create()
    telemetry: list = []
    options = build_options(session, telemetry, **option_overrides)

    texts: list[str] = []
    transcript: list[dict] = [{"role": "user", "content": user_message}]
    result_msg: Optional[ResultMessage] = None

    try:
        async with ClaudeSDKClient(options=options) as client:
            await client.query(user_message)
            async for msg in client.receive_response():
                if isinstance(msg, AssistantMessage) and msg.parent_tool_use_id is None:
                    session.step += 1
                    step_text = "".join(b.text for b in msg.content if isinstance(b, TextBlock))
                    if step_text:
                        texts.append(step_text)
                        transcript.append({"role": "assistant", "content": step_text})
                    for b in msg.content:
                        if isinstance(b, ToolUseBlock):
                            transcript.append({"role": "tool_call", "name": b.name,
                                               "content": json.dumps(b.input, indent=2)})
                    telemetry.append(emit_step_telemetry(
                        session_id=session.session_id,
                        step=session.step,
                        stop_reason=msg.stop_reason,
                    ))
                elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                    for b in msg.content:
                        if isinstance(b, ToolResultBlock):
                            content = b.content
                            if isinstance(content, list):
                                content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
                            transcript.append({"role": "tool_result", "content": content or ""})
                elif isinstance(msg, ResultMessage):
                    result_msg = msg
    except ResultError as exc:
        if exc.subtype == "error_max_turns":
            raise MaxStepsExceeded(
                f"Agent exceeded maximum of {MAX_AGENT_STEPS} turns without finishing"
            ) from exc
        raise AgentError("transient", f"Agent run failed: {exc}", is_retryable=True) from exc

    if result_msg is None:
        raise AgentError("dependency", "Agent SDK ended without a result message", is_retryable=True)
    if result_msg.subtype == "error_max_turns":
        raise MaxStepsExceeded(
            f"Agent exceeded maximum of {MAX_AGENT_STEPS} turns without finishing"
        )
    if result_msg.is_error:
        detail = "; ".join(result_msg.errors or []) or result_msg.result or result_msg.subtype
        raise AgentError("transient", f"Agent run failed: {detail}", is_retryable=True)

    return SdkAgentResult(
        text=result_msg.result or (texts[-1] if texts else ""),
        session_id=session.session_id,
        sdk_session_id=result_msg.session_id,
        steps_taken=result_msg.num_turns,
        escalations=[t.to_dict() for t in session.escalations],
        telemetry_records=[r.to_dict() for r in telemetry],
        total_cost_usd=result_msg.total_cost_usd,
        usage=result_msg.usage or {},
        transcript=transcript,
        models=sorted((result_msg.model_usage or {}).keys()),
    )
