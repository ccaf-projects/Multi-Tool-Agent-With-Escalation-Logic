"""Run one eval case through the real Agent SDK entry point, in its own process.

Usage: python -m evals.support_fcr.worker <case.json>
Prints one line "RESULT:<json>" on stdout. A fresh process per case means a
fresh mock backend and session, so cases can run concurrently without sharing
refunds or tickets.

The scripted customer: after each agent turn that ends with a question, the
next scripted reply (if any) is sent in the same conversation.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time

from src.agent.config import AGENT_SDK_SYSTEM_PROMPT
from src.agent.error_handler import AgentError, MaxStepsExceeded
from src.agent.sdk import run
from src.agent.session import SessionContext
from src.agent.tools import mock_data

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _end_state(session: SessionContext, agent_texts: list[str]) -> dict:
    refunds = [
        {"order_id": r["orderId"], "sku": r["sku"], "amount": r["refundAmount"]}
        for r in mock_data.RETURNS.values() if r["resolution"] == "refund"
    ] + [
        {"invoice_id": r["invoiceId"], "amount": r["amount"]}
        for r in mock_data.INVOICE_REFUNDS.values()
    ]
    tickets = [{"ticket_id": t.ticket_id, "category": t.context.get("category"), "priority": t.priority,
                "reason": t.reason} for t in session.escalations]
    return {"refunds": refunds, "tickets": tickets, "agent_text": "\n\n".join(agent_texts)}


async def run_case(case: dict) -> dict:
    mock_data.reset()
    session = SessionContext.create()
    trace = [{"role": "system", "content": AGENT_SDK_SYSTEM_PROMPT}]
    usage = {k: 0 for k in USAGE_KEYS}
    agent_texts: list[str] = []
    models: set[str] = set()
    cost, turns, tool_calls, customer_turns = 0.0, 0, 0, 1
    status, error = "ok", None
    replies = list(case.get("replies", []))
    message, resume = case["message"], None
    start = time.monotonic()

    while True:
        try:
            res = await run(message, session=session, **({"resume": resume} if resume else {}))
        except MaxStepsExceeded as exc:
            status, error = "max_turns", str(exc)
            break
        except AgentError as exc:
            return {"error": {"class": "harness_or_serving", "message": str(exc)},
                    "usage": usage, "models": sorted(models), "cost_usd": cost}

        trace += res.transcript
        agent_texts += [t["content"] for t in res.transcript if t["role"] == "assistant"]
        tool_calls += sum(1 for t in res.transcript if t["role"] == "tool_call")
        for k in USAGE_KEYS:
            usage[k] += int((res.usage or {}).get(k, 0) or 0)
        models.update(res.models)
        cost += res.total_cost_usd or 0.0
        turns += res.steps_taken

        if replies and "?" in (res.text or ""):
            message, resume = replies.pop(0), res.sdk_session_id
            customer_turns += 1
            continue
        break

    return {
        "status": status,
        "error": error,
        "end_state": _end_state(session, agent_texts),
        "trace": trace,
        "usage": usage,
        "models": sorted(models),
        "cost_usd": round(cost, 6),
        "latency_s": round(time.monotonic() - start, 2),
        "tool_calls": tool_calls,
        "turns": turns,
        "customer_turns": customer_turns,
        "replies_unused": len(replies),
    }


def main() -> None:
    with open(sys.argv[1]) as f:
        case = json.load(f)
    result = asyncio.run(run_case(case))
    print("RESULT:" + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
