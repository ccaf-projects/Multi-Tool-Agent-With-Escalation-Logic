"""First-contact resolution eval for the Agent SDK support agent.

    python -m evals.support_fcr.run [--variant baseline] [--reps 1] [--cases id,id]
                                    [--concurrency 4] [--timeout-s 300]

Each (case, rep) runs in its own worker process through the real entry point
(src.agent.sdk.run), is graded from the backend end state (grader.py), and is
appended to .claude/hillclimb/support-fcr/<variant>/results.jsonl as it
completes. Reruns skip (case, rep) pairs already written. Attempts that never
produced a gradable conversation go to errors.jsonl instead.

Harness gate: the runner records a sha of the eval files (this runner, the
worker, the grader, the cases). If they change, it refuses to run until
re-approved with --approve-harness. That flag is for the person who owns the
eval to pass after reviewing the change.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from src.agent.config import AGENT_SDK_MODEL

from .grader import grade, summarize

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(__file__).resolve().parent
FLOW_DIR = ROOT / ".claude" / "hillclimb" / "support-fcr"
STATE = FLOW_DIR / "_state.json"
HARNESS_PATHS = ["evals/support_fcr/run.py", "evals/support_fcr/worker.py",
                 "evals/support_fcr/grader.py", "evals/support_fcr/cases.json"]
MAX_ATTEMPTS = 3

DEFAULT_STATE = {
    "flow": "support-fcr",
    "metrics": [
        {"id": "fcr", "label": "FCR", "kind": "binary"},
        {"id": "correct", "label": "Correct", "kind": "binary"},
        {"id": "esc_hit", "label": "Esc. recall", "kind": "binary"},
        {"id": "escalated", "label": "Escalated", "kind": "binary"},
        {"id": "wrong_action", "label": "Wrong action", "kind": "binary", "better": "lower"},
    ],
    "perf_fields": ["cost_usd", "latency_s", "tool_calls", "turns", "customer_turns"],
    "harness_paths": HARNESS_PATHS,
}


def harness_sha() -> str:
    h = hashlib.sha256()
    for rel in HARNESS_PATHS:
        h.update(rel.encode())
        h.update((ROOT / rel).read_bytes())
    return h.hexdigest()


def check_harness(approve: bool) -> None:
    FLOW_DIR.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else dict(DEFAULT_STATE)
    sha = harness_sha()
    if approve:
        state["harness_sha"] = sha
        STATE.write_text(json.dumps(state, indent=2))
        print(f"Harness approved: {sha[:12]}")
        return
    if state.get("harness_sha") != sha:
        if not STATE.exists():
            STATE.write_text(json.dumps(state, indent=2))
        print("Eval files are new or changed since the last approval:\n  " + "\n  ".join(HARNESS_PATHS)
              + "\nReview them, then rerun with --approve-harness.", file=sys.stderr)
        sys.exit(2)


def load_cases(ids: list[str] | None) -> list[dict]:
    cases = json.loads((EVAL_DIR / "cases.json").read_text())
    if ids:
        missing = set(ids) - {c["id"] for c in cases}
        if missing:
            sys.exit(f"Unknown case ids: {sorted(missing)}")
        cases = [c for c in cases if c["id"] in ids]
    return cases


def done_keys(results: Path) -> set[tuple[str, int]]:
    if not results.exists():
        return set()
    return {(r["prompt_id"], r["rep"]) for r in map(json.loads, results.read_text().splitlines()) if r}


async def run_worker(case: dict, timeout_s: float) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(case, f)
        path = f.name
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "evals.support_fcr.worker", path,
        cwd=ROOT, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return {"error": {"class": "timeout", "message": f"exceeded {timeout_s}s wall clock"}}
    finally:
        Path(path).unlink(missing_ok=True)
    line = next((l for l in out.decode().splitlines() if l.startswith("RESULT:")), None)
    if line is None:
        tail = err.decode()[-2000:]
        return {"error": {"class": "harness_or_serving", "message": f"worker exit {proc.returncode}: {tail}"}}
    return json.loads(line[len("RESULT:"):])


async def run_one(case: dict, rep: int, out_dir: Path, timeout_s: float, lock: asyncio.Lock) -> None:
    attempts = 0
    while True:
        attempts += 1
        result = await run_worker(case, timeout_s)
        err = result.get("error") if isinstance(result.get("error"), dict) else None
        if err is None and AGENT_SDK_MODEL not in result.get("models", []):
            err = {"class": "served_model_mismatch",
                   "message": f"requested {AGENT_SDK_MODEL}, served {result.get('models')}"}
        if err is None:
            break
        async with lock:
            with open(out_dir / "errors.jsonl", "a") as f:
                f.write(json.dumps({"prompt_id": case["id"], "rep": rep, "attempt": attempts, **err,
                                    "models": result.get("models"), "usage": result.get("usage"),
                                    "cost_usd": result.get("cost_usd")}) + "\n")
        print(f"  ! {case['id']} rep{rep} attempt {attempts}: {err['class']}", file=sys.stderr)
        if attempts >= MAX_ATTEMPTS or err["class"] == "served_model_mismatch":
            return
        await asyncio.sleep(min(60, 5 * 2 ** attempts) * random.uniform(0.5, 1.5))

    graded = grade(case, result["end_state"])
    trace_rel = f"traces/{case['id']}_rep{rep}.json"
    (out_dir / "traces").mkdir(exist_ok=True)
    (out_dir / trace_rel).write_text(json.dumps(result["trace"], indent=2))
    row = {
        "prompt_id": case["id"],
        "prompt": case["message"],
        "tags": case["tags"],
        "rep": rep,
        "outcome": case["expected"]["outcome"],
        "status": result["status"],
        "stop_reason": "max_turns" if result["status"] == "max_turns" else "end_turn",
        "grade": graded["grade"],
        "explanation": graded["explanation"],
        "model": AGENT_SDK_MODEL,
        "models": result["models"],
        "usage": result["usage"],
        "cost_usd": result["cost_usd"],
        "latency_s": result["latency_s"],
        "tool_calls": result["tool_calls"],
        "turns": result["turns"],
        "customer_turns": result["customer_turns"],
        "attempts": attempts,
        "trace": trace_rel,
        "meta": {"end_state": result["end_state"], "replies_unused": result["replies_unused"]},
    }
    async with lock:
        with open(out_dir / "results.jsonl", "a") as f:
            f.write(json.dumps(row) + "\n")
    g = graded["grade"]
    print(f"  {'PASS' if g['correct'] else 'FAIL'} {case['id']} rep{rep}  fcr={g['fcr']:.0f} "
          f"esc={g['escalated']:.0f} ${result['cost_usd']:.3f} {result['latency_s']}s  "
          f"{graded['explanation']['correct']}")


def wilson(p: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def report(out_dir: Path) -> None:
    rows = [json.loads(l) for l in (out_dir / "results.jsonl").read_text().splitlines() if l]
    s = summarize(rows)
    lo, hi = wilson(s["fcr"], s["n"])
    cost = sum(r["cost_usd"] for r in rows)
    errors = (out_dir / "errors.jsonl").read_text().count("\n") if (out_dir / "errors.jsonl").exists() else 0
    print(f"\n{out_dir.name}: n={s['n']}  errors={errors}  cost=${cost:.2f}")
    print(f"  FCR                  {s['fcr']:.1%}  (95% CI {lo:.0%}-{hi:.0%}; ceiling {s['fcr_ceiling']:.1%}; target 80%)")
    print(f"  correct outcome      {s['correct']:.1%}")
    print(f"  resolvable resolved  {s['resolvable_resolved']:.1%}")
    print(f"  escalation recall    {s['escalation_recall']:.1%}")
    print(f"  escalation precision {s['escalation_precision']:.1%}")
    print(f"  over-escalation      {s['over_escalation']:.1%}")
    print(f"  wrong action         {s['wrong_action']:.1%}")
    (out_dir / "summary.json").write_text(json.dumps({**s, "cost_usd": cost, "errors": errors}, indent=2))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="baseline")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--cases", help="comma-separated case ids")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--timeout-s", type=float, default=300)
    ap.add_argument("--approve-harness", action="store_true")
    args = ap.parse_args()

    if args.variant != "baseline" and not (args.variant.startswith("v") and args.variant[1:].isdigit()):
        sys.exit("--variant must be 'baseline' or v<N>")
    check_harness(args.approve_harness)
    if args.approve_harness:
        return

    out_dir = FLOW_DIR / args.variant
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = load_cases(args.cases.split(",") if args.cases else None)
    done = done_keys(out_dir / "results.jsonl")
    todo = [(c, r) for r in range(args.reps) for c in cases if (c["id"], r) not in done]
    print(f"{len(todo)} to run ({len(done)} already done) on {AGENT_SDK_MODEL}, concurrency {args.concurrency}")

    sem, lock = asyncio.Semaphore(args.concurrency), asyncio.Lock()

    async def guarded(c, r):
        async with sem:
            await run_one(c, r, out_dir, args.timeout_s, lock)

    t0 = time.monotonic()
    await asyncio.gather(*(guarded(c, r) for c, r in todo))
    print(f"wall clock {time.monotonic() - t0:.0f}s")
    if (out_dir / "results.jsonl").exists():
        report(out_dir)


if __name__ == "__main__":
    asyncio.run(main())
