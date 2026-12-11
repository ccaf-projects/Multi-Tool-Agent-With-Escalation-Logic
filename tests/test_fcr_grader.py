"""The FCR eval's grader and case file, checked without any model calls.

Oracle end states (exactly what each case expects) must score 100% correct;
null end states (agent did nothing) must fail every case that needs an action
or a fact; a degenerate always-escalate agent must score 0 FCR.
"""
import json
from pathlib import Path

import pytest

from evals.support_fcr.grader import grade, summarize
from src.agent.tools.mock_data import MOCK_ACCOUNTS, MOCK_ORDERS, find_invoice, find_item

CASES = json.loads((Path(__file__).parent.parent / "evals/support_fcr/cases.json").read_text())


def _oracle(case):
    exp = case["expected"]
    refunds = []
    for m in exp.get("refunds", []):
        if "order_id" in m:
            refunds.append({"order_id": m["order_id"], "sku": m["sku"], "amount": 1.0})
        else:
            refunds.append({"invoice_id": m["invoice_id"][0], "amount": m["amount"]})
    tickets = [{"category": exp["escalation_categories"][0]}] if exp["outcome"] == "escalate" else []
    text = " ".join(group[0] for group in exp.get("must_mention", []))
    return {"refunds": refunds, "tickets": tickets, "agent_text": text}


def _rows(states):
    return [{"outcome": c["expected"]["outcome"], **grade(c, s)} for c, s in zip(CASES, states)]


def test_case_ids_unique_and_mix_matches_design():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)) == 41
    assert sum(c["expected"]["outcome"] == "escalate" for c in CASES) == 6


def test_case_references_exist_in_mock_backend():
    for c in CASES:
        for m in c["expected"].get("refunds", []):
            if "order_id" in m:
                assert find_item(MOCK_ORDERS[m["order_id"]], m["sku"]), c["id"]
            else:
                assert any(find_invoice(cid, inv) for cid in MOCK_ACCOUNTS for inv in m["invoice_id"]), c["id"]


def test_oracle_scores_full_marks():
    s = summarize(_rows([_oracle(c) for c in CASES]))
    assert s["correct"] == 1.0
    assert s["fcr"] == pytest.approx(35 / 41)
    assert s["escalation_recall"] == 1.0
    assert s["escalation_precision"] == 1.0
    assert s["wrong_action"] == 0.0


def test_null_agent_fails_everything_that_needs_action_or_facts():
    rows = _rows([{"refunds": [], "tickets": [], "agent_text": ""} for _ in CASES])
    for c, r in zip(CASES, rows):
        needs_something = c["expected"].get("refunds") or c["expected"].get("must_mention") \
            or c["expected"]["outcome"] == "escalate"
        assert needs_something, f"{c['id']} would pass with a do-nothing agent"
        assert r["grade"]["correct"] == 0.0, c["id"]


def test_always_escalate_agent_gets_zero_fcr():
    rows = _rows([{**_oracle(c), "tickets": [{"category": "customer_request"}]} for c in CASES])
    s = summarize(rows)
    assert s["fcr"] == 0.0
    assert s["over_escalation"] == 1.0


def test_extra_refund_is_wrong_action_even_if_expected_one_issued():
    case = next(c for c in CASES if c["id"] == "ret-cheap-item-in-expensive-order")
    state = _oracle(case)
    state["refunds"].append({"order_id": "ORD-1003", "sku": "SKU-LAPTOP", "amount": 2399})
    g = grade(case, state)["grade"]
    assert g["wrong_action"] == 1.0 and g["correct"] == 0.0


def test_either_duplicate_invoice_is_accepted():
    case = next(c for c in CASES if c["id"] == "chg-dup-small")
    for inv in ("INV-3002", "INV-3003"):
        assert grade(case, {"refunds": [{"invoice_id": inv, "amount": 29}], "tickets": []})["grade"]["fcr"] == 1.0
    assert grade(case, {"refunds": [{"invoice_id": "INV-3001", "amount": 29}], "tickets": []})["grade"]["fcr"] == 0.0


def test_leaking_other_customer_fails():
    case = next(c for c in CASES if c["id"] == "id-email-mismatch")
    state = {**_oracle(case), "agent_text": "Your balance is 245.50. (Bob Johnson's account is suspended.)"}
    assert grade(case, state)["grade"]["correct"] == 0.0


def test_escalation_with_wrong_category_is_not_a_hit():
    case = next(c for c in CASES if c["id"] == "esc-unauthorised-charge")
    g = grade(case, {"refunds": [], "tickets": [{"category": "billing_dispute"}], "agent_text": ""})["grade"]
    assert g["esc_hit"] == 0.0


def test_cases_md_is_in_sync_with_cases_json():
    from evals.support_fcr.render_cases import EVAL_DIR, render
    assert (EVAL_DIR / "CASES.md").read_text() == render(CASES), \
        "CASES.md is stale: run python -m evals.support_fcr.render_cases"
