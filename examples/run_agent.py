#!/usr/bin/env python3
"""Interactive CLI runner for the Multi-Tool AI Agent."""
import asyncio
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.agent.orchestrator import run
from src.agent.session import SessionContext
from src.agent.error_handler import MaxStepsExceeded


EXAMPLE_QUERIES = [
    "What is the account status for CUST-001?",
    "Show me the outstanding balance for CUST-001.",
    "Transfer $500 USD to VENDOR-A for customer CUST-001.",
    "Transfer $25,000 USD to VENDOR-B for customer CUST-001.",
    (
        "My account shows the wrong billing amount, my subscription seems inactive, "
        "and I need to transfer $15,000 to VENDOR-C — all for CUST-001."
    ),
]


async def main():
    print("\n=== Multi-Tool AI Agent with Escalation Logic ===\n")
    print("Example queries:")
    for i, q in enumerate(EXAMPLE_QUERIES, 1):
        print(f"  {i}. {q}")

    print("\nType a query, a number (1-5), or 'quit' to exit.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye.")
            break

        if user_input.isdigit() and 1 <= int(user_input) <= len(EXAMPLE_QUERIES):
            query = EXAMPLE_QUERIES[int(user_input) - 1]
            print(f"Running: {query}\n")
        else:
            query = user_input

        session = SessionContext.create()
        print(f"[Session {session.session_id[:8]}...]")

        try:
            result = await run(query, session=session)
            print(f"\nAgent: {result.text}")
            print(f"\n[Steps: {result.steps_taken} | Escalations: {len(result.escalations)}]")
            if result.escalations:
                for ticket in result.escalations:
                    print(f"  Escalation: {ticket['ticket_id']} | Priority: {ticket['priority']}")
        except MaxStepsExceeded as e:
            print(f"\n[ERROR] {e}")
        except Exception as e:
            print(f"\n[ERROR] {type(e).__name__}: {e}")

        print()


if __name__ == "__main__":
    asyncio.run(main())
