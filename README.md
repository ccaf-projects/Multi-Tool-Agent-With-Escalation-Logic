# Multi-Tool AI Agent with Escalation Logic

A production-ready agentic system demonstrating MCP tool integration, precise tool selection governance, stop_reason-controlled execution loops, structured error handling with retry policies, pre-execution business rule interception, escalation workflows, multi-concern decomposition, and full observability.

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                       User / CLI / Application                       │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ user_message: str
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                         Orchestrator                                 │
│                    (src/agent/orchestrator.py)                       │
│                                                                      │
│  SessionContext ──► while step < MAX_AGENT_STEPS (10):              │
│                          │                                           │
│                          ▼                                           │
│             ┌────────────────────────┐                               │
│             │   AsyncAnthropic SDK   │  ◄── TOOL_DEFINITIONS        │
│             │  messages.create(...)  │      SYSTEM_PROMPT            │
│             └───────────┬────────────┘      conversation history     │
│                         │ Message(stop_reason, content)              │
│                         ▼                                            │
│              ┌──────────────────────┐                                │
│              │  stop_reason check   │                                │
│              │  end_turn → return   │                                │
│              │  tool_use → process  │                                │
│              └──────────┬───────────┘                                │
│                         │ tool_use blocks (1..N)                     │
│                         ▼                                            │
│              ┌──────────────────────┐                                │
│              │  asyncio.gather(...)  │  ← parallel (multi-concern)   │
│              │  per tool_use block:  │                               │
│              │   1. Pydantic validate│                               │
│              │   2. INTERCEPT hook  │                                │
│              │   3. Execute tool    │                                │
│              │   4. Emit telemetry  │                                │
│              └──────────────────────┘                                │
└──────────────────────────────────────────────────────────────────────┘
         │                │                 │                │
         ▼                ▼                 ▼                ▼
  CustomerAccount   BillingAccount   PaymentExecution  CaseEscalation
  Lookup            Lookup           Tool              Tool
  (profile only)    (billing only)   (post-intercept)  (tickets)

                              ▲
                              │ blocks if amount > $10,000
                    ┌─────────┴──────────┐
                    │    Interceptor      │
                    │ (interceptor.py)    │
                    │  amount > $10K?     │
                    │    → escalate()     │
                    │    → BlockedResult  │
                    └────────────────────┘

┌──────────────────────────────────────────────────────────────────────┐
│  Error Handler │ transient→retry(3x) │ validation→explain           │
│                │ permission→deny     │ dependency→1 retry           │
│                │ business_rule→escalate (via interceptor)           │
└──────────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────────┐
│  Telemetry (per step): sessionId | step | toolName | latencies       │
│                        stopReason | retryCount | errorCategory       │
│                        escalationTriggered → JSON log                │
└──────────────────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# Install dependencies
pip install -r requirements-dev.txt

# Run tests (no API key required — fully mocked)
pytest tests/ -v

# Run failure injection demo (no API key required)
python examples/failure_injection.py

# Run interactive agent (requires API key)
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
python examples/run_agent.py
```

## Project Structure

```
src/agent/
├── config.py              # Constants: MODEL, MAX_AGENT_STEPS=10, PAYMENT_LIMIT=$10,000
├── session.py             # SessionContext (UUID, messages, step counter, escalations)
├── orchestrator.py        # Agentic loop: stop_reason control, tool dispatch, gather
├── interceptor.py         # Pre-execution business rule hook
├── error_handler.py       # Error classification + async_retry with exponential backoff
├── telemetry.py           # Structured JSON telemetry emission
├── models/
│   ├── tool_inputs.py     # Pydantic v2 schemas for all 4 tools
│   ├── tool_outputs.py    # EscalationTicket, BlockedOperationResult, InterceptionResult
│   └── telemetry.py      # StepTelemetry dataclass
└── tools/
    ├── definitions.py     # Anthropic ToolParam dicts (precise descriptions prevent confusion)
    ├── customer_account.py
    ├── billing_account.py
    ├── payment_execution.py
    └── case_escalation.py
```

## MCP Tool Definitions

| Tool | Purpose | Boundary |
|---|---|---|
| `CustomerAccountLookup` | Account profile: status, plan, tier, owner | NOT for financial data |
| `BillingAccountLookup` | Financial: balances, invoices, payment methods | NOT for profile data |
| `PaymentExecutionTool` | Execute payments/transfers | Amounts > $10,000 are intercepted |
| `CaseEscalationTool` | Create escalation tickets for blocked operations | Returns traceable ticket ID |

## Error Categories

| Category | Behavior | Retryable |
|---|---|---|
| `transient` | Exponential backoff, max 3 retries | Yes |
| `validation` | Explain issue to user, no retry | No |
| `permission` | Deny + explain access limitation | No |
| `business_rule` | Trigger CaseEscalationTool | No |
| `dependency` | 1 retry, then partial completion | Once |

## Test Suite

```bash
pytest tests/ -v
```

| Test File | Covers |
|---|---|
| `test_tool_selection.py` | TC1: Tool ambiguity (account vs billing) |
| `test_agent_loop.py` | TC2: Loop correctness + TC9: MAX_AGENT_STEPS |
| `test_retry_logic.py` | TC3: Transient retry + TC7: Dependency failure |
| `test_validation_errors.py` | TC4: Missing/invalid inputs |
| `test_permission_errors.py` | TC5: Permission denial, no retry |
| `test_business_rules.py` | TC6: $25,000 payment blocked + escalated |
| `test_multiconcern.py` | TC8: Multi-intent decomposition + synthesis |

## Telemetry Schema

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

## Compatibility

The patterns implemented here are portable to:
- **LangGraph** — replace `orchestrator.py` with a StateGraph; tools map to nodes
- **AutoGen** — tools become `FunctionTool` wrappers; orchestrator becomes a `ConversableAgent`
- **CrewAI** — tools become `@tool` decorated functions; orchestrator becomes a `Crew`
- **Azure AI Foundry** — tools register as OpenAI function-calling schemas
- **OpenAI Responses API** — tool definitions already use compatible JSON schema format
# Multi-Tool-Agent-With-Escalation-Logic
