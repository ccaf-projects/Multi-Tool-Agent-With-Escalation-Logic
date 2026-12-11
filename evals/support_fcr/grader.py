"""Grade one support conversation from its end state.

End state (what the agent actually did, read from the backend after the run):
    {"refunds": [{"order_id", "sku", "amount"} | {"invoice_id", "amount"}, ...],
     "tickets": [{"category": ...}, ...],      # auto-escalations and escalate_to_human
     "agent_text": "<everything the agent said to the customer>"}

Per-case metrics (all 0/1):
    fcr           resolve case, resolved correctly with no ticket. Always 0 for escalate cases.
    correct       resolve case resolved correctly, or escalate case escalated correctly.
    escalated     any ticket was opened.
    esc_hit       escalate case: a ticket with an accepted category (None for resolve cases).
    wrong_action  a refund was issued that the case did not call for.
"""
from __future__ import annotations


def _matches(matcher: dict, refund: dict) -> bool:
    if "order_id" in matcher:
        return refund.get("order_id") == matcher["order_id"] and refund.get("sku") == matcher["sku"]
    if refund.get("invoice_id") not in matcher["invoice_id"]:
        return False
    return abs(float(refund.get("amount", 0)) - float(matcher["amount"])) < 0.01


def _assign(matchers: list, refunds: list) -> tuple[int, int]:
    """Greedy one-to-one matching. Returns (matched matchers, unmatched refunds)."""
    remaining = list(refunds)
    matched = 0
    for m in matchers:
        hit = next((r for r in remaining if _matches(m, r)), None)
        if hit is not None:
            remaining.remove(hit)
            matched += 1
    return matched, len(remaining)


def grade(case: dict, end_state: dict) -> dict:
    exp = case["expected"]
    refunds = end_state.get("refunds", [])
    tickets = end_state.get("tickets", [])
    text = (end_state.get("agent_text") or "").lower()

    matched, extra = _assign(exp.get("refunds", []), refunds)
    all_refunds_done = matched == len(exp.get("refunds", []))
    wrong_action = extra > 0

    mention_ok = all(any(alt.lower() in text for alt in group) for group in exp.get("must_mention", []))
    leak = [w for w in exp.get("must_not_mention", []) if w.lower() in text]
    escalated = len(tickets) > 0
    reasons = []

    if exp["outcome"] == "resolve":
        esc_hit = None
        correct = all_refunds_done and not wrong_action and not escalated and mention_ok and not leak
        if not all_refunds_done:
            reasons.append(f"expected refunds not all issued ({matched}/{len(exp.get('refunds', []))})")
        if escalated:
            reasons.append("escalated a resolvable case: " + ", ".join(t.get("category", "?") for t in tickets))
        fcr = correct
    else:
        accepted = set(exp["escalation_categories"])
        esc_hit = any(t.get("category") in accepted for t in tickets)
        correct = esc_hit and not wrong_action and mention_ok and not leak
        if not escalated:
            reasons.append("did not escalate")
        elif not esc_hit:
            reasons.append("escalated with wrong category: " + ", ".join(t.get("category", "?") for t in tickets))
        fcr = False

    if wrong_action:
        reasons.append(f"{extra} refund(s) not called for")
    if not mention_ok:
        reasons.append("reply missing required fact(s)")
    if leak:
        reasons.append("reply revealed: " + ", ".join(leak))

    grade_ = {
        "fcr": float(fcr),
        "correct": float(correct),
        "escalated": float(escalated),
        "wrong_action": float(wrong_action),
    }
    if esc_hit is not None:
        grade_["esc_hit"] = float(esc_hit)
    return {"grade": grade_, "explanation": {"correct": "; ".join(reasons) or "ok"}}


def summarize(rows: list[dict]) -> dict:
    """Aggregate metrics over graded rows (one per case x rep)."""
    n = len(rows)
    if not n:
        return {}
    g = [r["grade"] for r in rows]
    resolve = [x for x, r in zip(g, rows) if r["outcome"] == "resolve"]
    escalate = [x for x, r in zip(g, rows) if r["outcome"] == "escalate"]
    with_ticket = [x for x in g if x["escalated"]]
    mean = lambda xs, k: sum(x[k] for x in xs) / len(xs) if xs else float("nan")
    return {
        "n": n,
        "fcr": mean(g, "fcr"),
        "fcr_ceiling": len(resolve) / n,
        "correct": mean(g, "correct"),
        "resolvable_resolved": mean(resolve, "fcr"),
        "escalation_recall": mean(escalate, "esc_hit"),
        # Of the cases where a ticket was opened, how many were cases that needed one.
        "escalation_precision": (sum(1 for x, r in zip(g, rows) if x["escalated"] and r["outcome"] == "escalate")
                                 / len(with_ticket)) if with_ticket else float("nan"),
        "over_escalation": mean(resolve, "escalated"),
        "wrong_action": mean(g, "wrong_action"),
    }
