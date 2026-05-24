# Sequence Diagrams

## Happy Path — Single Tool Call

```
User          Orchestrator    AsyncAnthropic     Interceptor    ToolExecutor
 │                │                │                │               │
 │──run(msg)──►  │                │                │               │
 │               │──messages.create(tools, msgs)──►│               │
 │               │◄──Message(stop_reason=tool_use)─│               │
 │               │                │                │               │
 │               │──validate_tool_input()           │               │
 │               │──intercept_tool_call()──────────►│               │
 │               │◄──InterceptionResult(allowed=True)│              │
 │               │──executor(validated_input)───────────────────────►│
 │               │◄──{"success": true, "account": {...}}────────────│
 │               │──emit_telemetry()               │               │
 │               │                │                │               │
 │               │──messages.create(tools, msgs+result)►           │
 │               │◄──Message(stop_reason=end_turn) │               │
 │               │──emit_telemetry()               │               │
 │◄──AgentResult─│                │                │               │
```

## Business Rule Interception — Payment > $10,000

```
User          Orchestrator    AsyncAnthropic     Interceptor    PayExec    CaseEscalation
 │                │                │                │               │           │
 │──"Pay $25K"─► │                │                │               │           │
 │               │──messages.create──────────────►│               │           │
 │               │◄──Message(tool_use: PaymentExecutionTool $25K)  │           │
 │               │                │                │               │           │
 │               │──intercept_tool_call()──────────►               │           │
 │               │               (amount > $10,000)│               │           │
 │               │                │──execute_case_escalation()──────────────────►│
 │               │                │◄──EscalationTicket(ESC-XXXX, CRITICAL)───────│
 │               │◄──InterceptionResult(allowed=False, ticket)     │           │
 │               │  [PayExec executor: NEVER called]               │           │
 │               │──emit_telemetry(escalation_triggered=True)       │           │
 │               │                │                │               │           │
 │               │──messages.create(tool_result: blocked+ticket)──►│           │
 │               │◄──Message(end_turn: "Transfer blocked, ESC-XXXX created")    │
 │◄──AgentResult─│                │                │               │           │
```

## Multi-Concern — Parallel Tool Dispatch

```
User            Orchestrator    AsyncAnthropic    CustomerLookup  BillingLookup  PayExec
 │                  │                │                │               │             │
 │──"3 concerns"──► │                │                │               │             │
 │                  │──messages.create──────────────►│               │             │
 │                  │◄──Message(tool_use: [CustomerLookup, BillingLookup, PayExec])│
 │                  │                │                │               │             │
 │                  │──asyncio.gather([               │               │             │
 │                  │    execute(CustomerLookup),─────►│               │             │
 │                  │    execute(BillingLookup), ─────────────────────►│             │
 │                  │    execute(PayExec/$500)   ──────────────────────────────────►│
 │                  │  ]) ← all concurrent              │               │             │
 │                  │◄──[result1, result2, result3]   │               │             │
 │                  │──single user message with all 3 tool_results    │             │
 │                  │──messages.create──────────────►│               │             │
 │                  │◄──Message(end_turn: unified synthesis)          │             │
 │◄──AgentResult────│                │                │               │             │
```

## Transient Error — Retry with Backoff

```
Orchestrator    async_retry    ToolExecutor
 │                 │               │
 │──with_retry()─► │               │
 │                 │──attempt 1───►│
 │                 │◄──TimeoutError│
 │                 │──sleep(1.0s)  │
 │                 │──attempt 2───►│
 │                 │◄──TimeoutError│
 │                 │──sleep(2.0s)  │
 │                 │──attempt 3───►│
 │                 │◄──{"success": true}
 │◄──(result, retry_count=2)
```
