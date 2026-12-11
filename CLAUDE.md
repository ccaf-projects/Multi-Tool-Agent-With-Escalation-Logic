# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # Python 3.13 in use

.venv/bin/pytest                                                # all tests; no API key or model calls
.venv/bin/pytest tests/test_sdk_agent.py                        # one file
.venv/bin/pytest tests/test_sdk_agent.py::test_full_flow_get_customer_then_lookup_order_is_allowed

.venv/bin/python examples/failure_injection.py   # error-handling demo, no API calls
.venv/bin/python examples/run_sdk_agent.py       # interactive Agent SDK agent (real model calls)
.venv/bin/python examples/run_agent.py           # interactive Messages API agent (needs ANTHROPIC_API_KEY)
```

There is no linter or formatter configured.

The Agent SDK agent runs the bundled Claude Code CLI and uses whatever credentials it finds (`ANTHROPIC_API_KEY`, else the local Claude Code login). Anything that calls `src.agent.sdk.run` spends real money; the unit tests call tool handlers and hooks directly and never do.

## Architecture

A customer support agent with escalation logic, implemented twice over one shared core:

- **Messages API version** — `src/agent/orchestrator.py`: hand-written `stop_reason` loop, parallel tool calls via `asyncio.gather`, 7 tools defined in `tools/definitions.py` and dispatched through `TOOL_MODULES`. Prompt: `config.SYSTEM_PROMPT`.
- **Claude Agent SDK version** — `src/agent/sdk/`: the SDK runs the loop. The agent reaches the backend only through an in-process MCP server named `backend` with four tools (`get_customer`, `lookup_order`, `process_refund`, `escalate_to_human`; defined in `sdk/definitions.py`, implemented in `src/agent/backend.py`). Prompt: `config.AGENT_SDK_SYSTEM_PROMPT`. `sdk/agent.py:build_options` isolates the agent: `tools=[]`, `setting_sources=[]`, and `strict_mcp_config=True` (without it the CLI also loads the developer's claude.ai connectors such as Gmail and Drive).

Shared core:

- **`interceptor.py`** holds every business rule, keyed by tool name in `_CHECKS`. A check returns one of three outcomes: allowed; *denied* (`PolicyDenialResult`: outside policy, no ticket, `exceptionReviewAvailable`); or *escalated* (`BlockedOperationResult`: a ticket is opened immediately and recorded on the session). The orchestrator calls it inline; the SDK version calls it from the `PreToolUse` hook in `sdk/hooks.py`. Limits live in `config.py`.
- **`sdk/hooks.py`** runs, in a single callback, (1) the identify-first check (`lookup_order`/`process_refund` are denied for any `customer_id` not in `session.verified_customers`, which `get_customer` populates), then (2) the interceptor. Keep them in one callback: separate hooks can run concurrently, and a refused call could then still open a ticket.
- **`models/tool_inputs.py:INPUT_MODELS`** maps every tool name of both versions to its Pydantic model (camelCase fields for the Messages API tools, snake_case for the MCP tools). Both the hook and the handlers validate through it.
- **`session.py:SessionContext`** carries per-conversation state: escalation tickets, verified customers, and payment reservations (payments are reserved when approved, so parallel or split payments count toward the $10K limit, and released if execution fails).
- **Errors**: tools and backend functions return `{"success": False, "error": {"errorCategory", "isRetryable", "description"}}` rather than raising. `error_handler.async_retry` retries only `transient` and `dependency` categories. Tool results go back to Claude with `is_error`.
- **`tools/mock_data.py`** is the fake backend. Dates are relative to `date.today()` so policy windows stay valid. Refunds, returns and disputes created at runtime live in module-level dicts cleared by `mock_data.reset()`; `tests/conftest.py` resets them around every test.

Adding a tool means touching several of these places: for an MCP tool, `sdk/definitions.py`, `backend.py`, `sdk/tools.py` (`_call_backend`, `_ANNOTATIONS`), `INPUT_MODELS`, and if it is policy-governed, `interceptor._CHECKS` plus `REQUIRES_VERIFIED_CUSTOMER` in the hook. For a Messages API tool: `tools/definitions.py`, `TOOL_MODULES` in the orchestrator, and `INPUT_MODELS`.

Things that are easy to get wrong:

- Enum values (`EscalationCategory`, `ReturnReason`, `DisputeReason` in `tool_inputs.py`) are repeated as JSON-schema `enum` lists in `sdk/definitions.py` and `tools/definitions.py`. Change all three together.
- The two versions have separate prompts. Editing `AGENT_SDK_SYSTEM_PROMPT` does not affect the Messages API agent, and vice versa.
- Telemetry logs to stderr (`agent.telemetry`). Keep stdout clean: the eval worker reports its result as a single `RESULT:<json>` line on stdout.
- `ToolAnnotations` attributes are snake_case on the installed `mcp` package (`read_only_hint`, `destructive_hint`), though the wire format is camelCase.
- The SDK agent's model defaults to `claude-opus-5-5`; override with the `AGENT_SDK_MODEL` env var.

## First-contact resolution eval (`evals/support_fcr/`)

Measures the SDK agent against an 80% first-contact-resolution target. 41 cases in `cases.json` (35 resolve, 6 escalate, so the ceiling is 85.4%); `CASES.md` is a generated, human-readable copy: after changing `cases.json`, run `.venv/bin/python -m evals.support_fcr.render_cases` (a test fails if they drift). Each case runs in its own worker process (`worker.py`), because `mock_data` state is module-level; a scripted customer sends the next reply whenever the agent's turn ends with a question. `grader.py` scores the backend end state (refunds issued, tickets and their categories, required facts in the reply), not the transcript; `tests/test_fcr_grader.py` checks it with oracle and null inputs.

```bash
.venv/bin/python -m evals.support_fcr.run --cases <id>,<id>   # subset
.venv/bin/python -m evals.support_fcr.run --reps 2            # full run, resumable
```

Output goes to `.claude/hillclimb/support-fcr/<baseline|vN>/`. The runner refuses to start when `run.py`, `worker.py`, `grader.py` or `cases.json` changed since the last `--approve-harness`; that flag is for the user to pass after reviewing the change, not for Claude. Every eval run makes real model calls, so get the user's go-ahead first. Don't edit cases or the grader to raise the score; improve the agent instead.
