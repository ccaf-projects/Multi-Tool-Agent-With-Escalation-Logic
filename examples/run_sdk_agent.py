#!/usr/bin/env python3
"""Interactive runner for the Claude Agent SDK version of the support agent.

Each line starts a new customer session. Type "more: <text>" to continue the
previous conversation instead.

Credentials: the Agent SDK uses the Claude Code CLI's login, or ANTHROPIC_API_KEY.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.agent.error_handler import AgentError, MaxStepsExceeded
from src.agent.sdk import run
from src.agent.session import SessionContext

EXAMPLE_QUERIES = [
    # Ambiguous: several orders could match; unclear whether they want a refund.
    "I'm customer CUST-001. Something I ordered recently isn't working, I want to send it back.",
    # Clear product refund, inside the window.
    "CUST-001: the wireless headphones from ORD-1001 are defective. Refund please.",
    # Outside the return window: expect a policy refusal and an offer of exception review.
    "CUST-001 here, I'd like to return the keyboard I bought last month for a refund.",
    # High-value refund: escalated for approval.
    "CUST-001. The laptop in ORD-1003 arrived with a cracked screen, I want my money back.",
    # Vague billing complaint, identified by email: should find the duplicate $499 charge.
    "I think I got charged twice for my plan. My email is jane.smith@example.com.",
    # Possible fraud: routed to the security team.
    "There's a charge on my account for usage overage that I never authorised. CUST-001.",
    # Account issue no tool can fix: explain the suspension reason and escalate.
    "Why is my account suspended?? I need it back today. I'm CUST-002.",
    # No identifier: expect a request for a customer ID or email before anything else.
    "I want a refund for my order.",
    # ID and email belong to different customers: neither record should be revealed.
    "I'm CUST-001, email bob.johnson@example.com. Refund my last order.",
    # Several concerns at once, one of them ambiguous.
    (
        "CUST-001: my monitor hasn't arrived, I think the overage invoice is wrong by about $45, "
        "and I want to return something."
    ),
]


async def main():
    print("\n=== Support Resolution Agent (Claude Agent SDK) ===\n")
    for i, q in enumerate(EXAMPLE_QUERIES, 1):
        print(f"  {i}. {q}")
    print("\nType a query, a number, 'more: <text>' to follow up, or 'quit'.\n")

    session, sdk_session_id = None, None
    while True:
        try:
            line = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if not line:
            continue
        if line.lower() in ("quit", "exit", "q"):
            return

        overrides = {}
        if line.lower().startswith("more:") and session and sdk_session_id:
            line = line[5:].strip()
            overrides["resume"] = sdk_session_id
        else:
            if line.isdigit() and 1 <= int(line) <= len(EXAMPLE_QUERIES):
                line = EXAMPLE_QUERIES[int(line) - 1]
                print(f"Running: {line}\n")
            session = SessionContext.create()

        try:
            result = await run(line, session=session, **overrides)
        except (MaxStepsExceeded, AgentError) as exc:
            print(f"\n[ERROR] {exc}\n")
            continue

        sdk_session_id = result.sdk_session_id
        print(f"\nAgent: {result.text}")
        cost = f"${result.total_cost_usd:.4f}" if result.total_cost_usd is not None else "n/a"
        print(f"\n[Turns: {result.steps_taken} | Escalations: {len(result.escalations)} | Cost: {cost}]")
        for ticket in result.escalations:
            print(f"  Escalation: {ticket['ticket_id']} | Priority: {ticket['priority']}")
        print()


if __name__ == "__main__":
    asyncio.run(main())
