# Multi-Tool AI Agent with Escalation Logic

A customer support resolution agent that handles returns, refunds, billing problems and account issues, and knows when to hand a case to a human. Business rules are enforced in code before any tool runs, not left to the prompt. The backend (CRM, orders, payments) is mocked, so everything runs locally.

The agent is implemented twice over one shared core:

| | Claude Agent SDK version (`src/agent/sdk/`) | Messages API version (`src/agent/orchestrator.py`) |
|---|---|---|
| Agent loop | Run by the SDK (`ClaudeSDKClient`) | Hand-written `stop_reason` loop |
| Tools | 4 tools on a custom MCP server, `backend` | 7 tools (`tools/definitions.py`) |
| Business rules | `PreToolUse` hook calling the interceptor | Interceptor called inside the loop |
| Model | `claude-opus-5-5` (`AGENT_SDK_MODEL`) | `claude-sonnet-4-6` (`MODEL`) |
| Payments ($10,000 rule) | No | Yes |

Both share the input models, the business-rule interceptor, the retry policy, the telemetry and the mock backend.

## Quick Start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

pytest                                # all tests; no API key, no model calls
python examples/failure_injection.py  # error-handling demo; no model calls

python examples/run_sdk_agent.py      # Agent SDK agent (real model calls)
python examples/run_agent.py          # Messages API agent (real model calls)
```

The Agent SDK agent uses `ANTHROPIC_API_KEY` if set, otherwise your Claude Code login. The Messages API agent needs `ANTHROPIC_API_KEY`; copy `.env.example` to `.env` and set it there.

## Claude Agent SDK Version

The agent reaches the backend only through a custom MCP server, `backend`, running in-process (`create_sdk_mcp_server` in `sdk/tools.py`):

| MCP tool | Backend | Does | Allowed when |
|---|---|---|---|
| `get_customer` | CRM + billing | Identify the customer by ID and/or email; profile and billing summary (invoices, balance, disputes) | Always |
| `lookup_order` | Orders | Orders, items, delivery dates, return status | The customer was returned by `get_customer` in this conversation |
| `process_refund` | Payments | Product refund (order + SKU; issues a return label) or charge refund (invoice + amount) | Same, and the refund passes the business rules |
| `escalate_to_human` | Case management | Ticket for a specialist, with a category and handoff context | Always |

The operations behind the tools are in `src/agent/backend.py`. To connect a real system, replace its function there; tool names, schemas and rules stay as they are.

A `PreToolUse` hook (`sdk/hooks.py`) enforces two things in code, in this order:

1. **Identify the customer first.** `lookup_order` and `process_refund` are denied for any customer that `get_customer` hasn't returned in this conversation, and Claude is told to call `get_customer`. If an ID and email belong to different customers, `get_customer` reveals neither record.
2. **Business rules** (see [Business Rules](#business-rules)). Only checked once step 1 passes, so a refused call never opens a ticket.

The agent is isolated: no built-in Claude Code tools, no filesystem settings, and no MCP servers or claude.ai connectors other than `backend`. Runs are capped at 10 turns and $1.00.

```python
from src.agent.sdk import run
from src.agent.session import SessionContext

session = SessionContext.create()
result = await run("I was charged twice for my plan. I'm jane.smith@example.com", session=session)
print(result.text, result.escalations, result.total_cost_usd)

# Continue the same conversation
more = await run("Yes, refund the duplicate one.", session=session, resume=result.sdk_session_id)
```

### Ambiguous requests

Customers rarely name the order, invoice or remedy they want. The system prompt (`AGENT_SDK_SYSTEM_PROMPT` in `config.py`) has the agent:

- **Look before asking.** The billing summary and order list usually show which invoice or order "the double charge" or "my last order" means.
- **Ask when it's genuinely ambiguous.** If several records could match, or it's unclear the customer wants a refund at all, it asks once and lists the candidates.
- **Never refund on a guess.** `process_refund` only runs on values the customer stated or a lookup resolved to exactly one match.
- **Escalate what no tool can do.** Account changes (reactivation, closure, ownership, plan), replacements and delivery problems go to `escalate_to_human`, with what was checked and a recommendation.

## Business Rules

All rules live in `src/agent/interceptor.py`; limits are in `src/agent/config.py`. A rule has three possible outcomes:

- **Allowed**: the tool runs.
- **Refused**: outside policy. No ticket; the agent explains and offers an exception review, which it escalates if the customer asks.
- **Escalated**: valid but needs a human. A ticket is opened immediately and its ID returned to the agent.

| Request | Allowed | Refused | Escalated |
|---|---|---|---|
| Product refund or return | Delivered ≤ 30 days ago; refund ≤ $500 | Delivered > 30 days ago; final-sale item | Refund > $500 |
| Charge refund or billing dispute | Invoice ≤ 120 days old; ≤ $100 | Invoice > 120 days old | > $100 (billing team); unauthorised charge (security team, CRITICAL) |
| Payment transfer (Messages API only) | ≤ $10,000 to a destination per conversation | | > $10,000, including smaller payments that add up to more |

The backend also rejects refunds above the item or invoice amount, a second refund of the same item or invoice, and refunds on an invoice with an open dispute.

## First-Contact Resolution Eval

Target: **80%+ first-contact resolution (FCR)** while escalating the cases that need a human.

`evals/support_fcr/` runs the Agent SDK agent on 41 support conversations: 35 it should resolve itself and 6 that need a human, so the best possible FCR is 85.4%. The cases are in `cases.json`, with a readable copy in `CASES.md` (regenerate with `python -m evals.support_fcr.render_cases`). Each case runs through the real entry point in its own process with a fresh mock backend; a scripted customer answers the agent's questions.

Grading reads what the agent did in the backend, not what it said it did (`grader.py`):

| Metric | Meaning |
|---|---|
| FCR | Cases resolved in one conversation with no ticket, out of all cases |
| Escalation recall | Cases needing a human that got a ticket in an accepted category |
| Escalation precision | Tickets opened on cases that needed one |
| Over-escalation | Resolvable cases that were escalated anyway |
| Wrong action | Refunds the case didn't call for (should be 0) |

```bash
python -m evals.support_fcr.run --approve-harness        # after reviewing changes to the eval files
python -m evals.support_fcr.run --cases info-balance,esc-laptop-high-value   # a few cases
python -m evals.support_fcr.run --reps 2                 # full run; resumes where it left off
```

The runner refuses to start when the runner, worker, grader or cases have changed since the last `--approve-harness`. Results go to `.claude/hillclimb/support-fcr/<variant>/` (`results.jsonl`, `traces/`, `errors.jsonl`, `summary.json`); failed API calls and timeouts go to `errors.jsonl` instead of being scored as wrong answers.

## Messages API Version

```
User message
     │
     ▼
Orchestrator (orchestrator.py) ── while step < MAX_AGENT_STEPS (10)
     │
     ├─► messages.create(model, SYSTEM_PROMPT, TOOL_DEFINITIONS, history)
     │        stop_reason == end_turn  → return AgentResult
     │        stop_reason == tool_use  → run every tool_use block in parallel (asyncio.gather):
     │                                     1. validate input (Pydantic)
     │                                     2. interceptor: allowed / refused / escalated
     │                                     3. execute tool with retry policy
     │                                     4. emit telemetry
     └─► append tool results, loop; MaxStepsExceeded after 10 steps
```

| Tool | Purpose | Boundary |
|---|---|---|
| `CustomerAccountLookup` | Account profile: status, plan, owner, suspension reason | Not for financial data |
| `BillingAccountLookup` | Balances, invoices, payment methods, disputes | Not for profile data |
| `OrderLookup` | Orders, items, delivery dates, return status | Not for subscription invoices |
| `ReturnRequestTool` | Return one delivered item for a refund or replacement | Return rules enforced |
| `BillingDisputeTool` | Dispute one invoice, with a provisional credit | Dispute rules enforced |
| `PaymentExecutionTool` | Execute a payment or transfer | Payment rules enforced |
| `CaseEscalationTool` | Hand a case to a human, with a category | Not for cases the system already escalated |

## Error Handling

Tools return structured errors (`{"success": false, "error": {"errorCategory", "isRetryable", "description"}}`) instead of raising, and the agent receives them as error tool results.

| Category | Behavior |
|---|---|
| `transient` | Retried with exponential backoff and jitter, up to 3 retries |
| `dependency` | Retried like `transient`; if it still fails, the agent reports what couldn't be done and answers the rest |
| `validation` | Not retried; the agent explains or asks for the missing information |
| `permission` | Not retried; access is denied with an explanation |
| `business_rule` | Not retried; refused or escalated by the interceptor (see [Business Rules](#business-rules)) |

## Telemetry

One JSON line per step and per tool call, on the `agent.telemetry` logger (stderr):

```json
{
  "sessionId": "uuid4",
  "step": 2,
  "toolName": "PaymentExecutionTool",
  "toolLatencyMs": 12.4,
  "agentLatencyMs": 843.2,
  "stopReason": "tool_use",
  "retryCount": 0,
  "errorCategory": "business_rule",
  "escalationTriggered": true,
  "timestamp": "2026-05-24T10:00:00Z"
}
```

## Project Structure

```
src/agent/
├── config.py            # Model, limits, system prompts
├── interceptor.py       # Business rules: allowed / refused / escalated
├── backend.py           # Operations behind the MCP tools
├── session.py           # Per-conversation state: tickets, verified customers, payment totals
├── error_handler.py     # Error categories, async_retry
├── telemetry.py
├── orchestrator.py      # Messages API agent loop
├── sdk/                 # Claude Agent SDK agent
│   ├── agent.py         # ClaudeAgentOptions, run()
│   ├── definitions.py   # MCP tool definitions
│   ├── tools.py         # In-process MCP server "backend"
│   └── hooks.py         # PreToolUse hook: identify customer first, then business rules
├── models/              # Pydantic tool inputs, result types, telemetry record
└── tools/               # Messages API tool definitions and executors; mock_data.py
evals/support_fcr/       # FCR eval: cases, runner, worker, grader
examples/                # Interactive runners, failure-injection demo
```

## Tests

| File | Covers |
|---|---|
| `test_tool_selection.py` | Account vs billing tool selection |
| `test_agent_loop.py` | Loop control, `MAX_AGENT_STEPS` |
| `test_retry_logic.py` | Transient and dependency retries, backoff |
| `test_validation_errors.py` | Missing and invalid inputs |
| `test_permission_errors.py` | Permission denial, no retry |
| `test_business_rules.py` | Payment limit, split payments, escalation tickets |
| `test_multiconcern.py` | Several concerns in one message |
| `test_support_scenarios.py` | Returns, disputes, account issues |
| `test_sdk_agent.py` | MCP tools, identify-first hook, refund rules, agent options |
| `test_fcr_grader.py` | FCR grader on perfect, do-nothing and always-escalate agents; case file integrity |

## Compatibility

The patterns are portable to other agent frameworks:
- **LangGraph**: replace `orchestrator.py` with a StateGraph; tools map to nodes
- **AutoGen**: tools become `FunctionTool` wrappers; the orchestrator becomes a `ConversableAgent`
- **CrewAI**: tools become `@tool` functions; the orchestrator becomes a `Crew`
