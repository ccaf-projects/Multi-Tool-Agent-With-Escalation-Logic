"""Regenerate CASES.md, the human-readable review copy of cases.json.

    python -m evals.support_fcr.render_cases
"""
from __future__ import annotations

import json
import re
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent


def _expected(e: dict) -> str:
    parts = []
    for r in e.get("refunds", []):
        if "order_id" in r:
            parts.append(f"refund {r['order_id']}/{r['sku']}")
        else:
            parts.append(f"refund {' or '.join(r['invoice_id'])} ${r['amount']:.2f}")
    if e["outcome"] == "escalate":
        parts.append("ticket: " + " / ".join(e["escalation_categories"]))
    if not parts:
        parts.append("no refund, no ticket")
    if e.get("must_mention"):
        parts.append("says: " + "; ".join(" | ".join(g) for g in e["must_mention"]))
    if e.get("must_not_mention"):
        parts.append("never says: " + ", ".join(e["must_not_mention"]))
    return "; ".join(parts)


def _fence(text: str) -> str:
    """Fence longer than any run of backticks in the text, so the text can't close it."""
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    ticks = "`" * max(4, longest + 1)
    return f"{ticks}\n{text}\n{ticks}"


def render(cases: list[dict]) -> str:
    n = len(cases)
    esc = sum(c["expected"]["outcome"] == "escalate" for c in cases)
    out = [
        "# Support FCR eval: cases for review", "",
        "<!-- Generated from cases.json by `python -m evals.support_fcr.render_cases`. Do not edit. -->", "",
        f"{n} cases: {n - esc} the agent should resolve itself, {esc} that need a human. "
        f"Best possible FCR = {n - esc}/{n} = {(n - esc) / n:.1%}.", "",
        "A case **passes** when the backend end state matches `expected`: exactly the listed refunds "
        "(no others), a ticket only for escalate cases (in one of the listed categories), and the listed "
        "facts appear somewhere in what the agent told the customer. **FCR** counts resolve cases that "
        "pass; escalate cases never count toward FCR.", "",
        "Scripted replies are the customer's answers, sent in order whenever the agent's turn ends with "
        "a question.", "",
        "| # | id | tags | expected |", "|---|---|---|---|",
    ]
    out += [f"| {i} | `{c['id']}` | {', '.join(c['tags'])} | {_expected(c['expected'])} |"
            for i, c in enumerate(cases, 1)]
    out.append("")
    for i, c in enumerate(cases, 1):
        out += [f"## {i}. {c['id']}", "", f"Tags: {', '.join(c['tags'])}  ",
                "Expected: " + _expected(c["expected"]) + "  "]
        if c.get("note"):
            out.append("Why: " + c["note"])
        out += ["", "Customer:", "", _fence(c["message"]), ""]
        for j, reply in enumerate(c.get("replies", []), 1):
            out += [f"Scripted reply {j}:", "", _fence(reply), ""]
    return "\n".join(out)


def main() -> None:
    cases = json.loads((EVAL_DIR / "cases.json").read_text())
    (EVAL_DIR / "CASES.md").write_text(render(cases))
    print(f"Wrote CASES.md ({len(cases)} cases)")


if __name__ == "__main__":
    main()
