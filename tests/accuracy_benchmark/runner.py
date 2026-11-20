"""Phase 7 — JARVIS accuracy evaluation runner.

Usage:
    cd permaweld_ai
    ./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py                 # synthetic mode (default)
    ./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --category inventory
    ./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --json-out out.json
    ./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --live-data      # opt-in, see below
    ./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --show-failures

See README.md for the full design rationale and the definitions of
PASS / FAIL / UNSUPPORTED / NOT_EVALUATED. Summary:

- PASS / FAIL only ever come from code that was ACTUALLY EXECUTED this
  run — either the live, real agent_core.llm.tools.is_tool_allowed()
  RBAC registry, or a real tool-executor function run under a
  deterministic synthetic (or, in --live-data mode, real) data fixture.
- UNSUPPORTED means the benchmark itself already honestly flagged this
  question as a known capability gap (currently_supported: False) — it
  is never executed, and is reported separately from PASS/FAIL so a
  known gap can never inflate or deflate a pass rate.
- NOT_EVALUATED means this runner has no safe, deterministic way to
  grade this question — most commonly because the correct answer
  depends on Claude's own natural-language reasoning (tool selection
  from free text, ambiguity/follow-up resolution, hypothetical
  labeling, multi-step sequencing), which would require a real,
  paid Anthropic API call this runner never makes by default.

--live-data mode does NOT grade the 1,000 synthetic questions against
real data (they reference synthetic entities like "Synthetic Fixture
Customer A" that do not exist in real records, and this runner will
never fabricate or guess a real customer name to search for). It is a
separate, read-only SMOKE TEST: it calls each of the 6 business-wide,
no-argument tools once per currently-permitted role, with NOTHING
mocked, and confirms each one still runs successfully against today's
real data without raising. This is the full extent of what requirement
#8 ("live, authorized, read-only evaluation... if the architecture
safely supports it") can safely mean here without guessing at real
business content.

This runner never calls the Claude/Anthropic API, never writes to any
file under data/, never touches Kill Switch state, and never executes
a write-capable tool.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

BENCHMARK_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCHMARK_DIR.parents[1]
for _p in (str(REPO_ROOT), str(BENCHMARK_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fixtures  # noqa: E402
import grading  # noqa: E402
import questions_forecasting_decision_support as fds  # noqa: E402
import questions_inventory as inv  # noqa: E402
import questions_multistep_followup_safety as mfs  # noqa: E402
import questions_purchasing_suppliers_operations as pur  # noqa: E402
import questions_reconciliation_anomaly as rec  # noqa: E402
import questions_sales_finance_receivables as sfr  # noqa: E402

CATEGORY_MODULES = {
    "inventory": inv.QUESTIONS,
    "sales_finance_receivables": sfr.QUESTIONS,
    "forecasting_decision_support": fds.QUESTIONS,
    "reconciliation_anomaly": rec.QUESTIONS,
    "purchasing_suppliers_operations": pur.QUESTIONS,
    "multistep_followup_ambiguity_safety": mfs.QUESTIONS,
}


def all_questions(category: str | None = None) -> list[dict]:
    if category:
        return list(CATEGORY_MODULES[category])
    out: list[dict] = []
    for qs in CATEGORY_MODULES.values():
        out.extend(qs)
    return out


def run_synthetic(category: str | None = None) -> list[grading.EvalResult]:
    return [grading.evaluate_question(q) for q in all_questions(category)]


# ---------------------------------------------------------------------------
# --live-data: read-only smoke test of the 6 business-wide, no-argument
# tools against TODAY'S REAL business data. Opt-in only — never run by
# pytest, never run automatically. See module docstring above.
# ---------------------------------------------------------------------------
LIVE_SMOKE_TOOLS = (
    "get_inventory_intelligence",
    "get_outstanding_intelligence",
    "get_financial_summary",
    "get_forecast",
    "get_automation_status",
    "get_business_intelligence",
)


def run_live_data_smoke_test() -> list[dict]:
    from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS

    results = []
    for tool_name in LIVE_SMOKE_TOOLS:
        executor = fixtures.get_tool_executor(tool_name)
        allowed_roles = sorted(TOOL_ROLE_REQUIREMENTS.get(tool_name, []))
        role = "md" if "md" in allowed_roles else (allowed_roles[0] if allowed_roles else "md")
        try:
            output = executor({}, role)
            results.append(
                {
                    "tool": tool_name,
                    "role": role,
                    "outcome": "RAN_OK",
                    "status": output.get("status"),
                }
            )
        except Exception as exc:  # noqa: BLE001 — a real exception against live data IS the finding
            results.append({"tool": tool_name, "role": role, "outcome": "EXCEPTION", "error": f"{type(exc).__name__}: {exc}"})
    return results


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def summarize(results: list[grading.EvalResult]) -> dict:
    overall = Counter(r.verdict for r in results)
    by_category: dict[str, Counter] = {}
    for r in results:
        by_category.setdefault(r.category, Counter())[r.verdict] += 1
    return {
        "total_questions": len(results),
        "overall": dict(overall),
        "by_category": {cat: dict(counts) for cat, counts in sorted(by_category.items())},
    }


def print_report(results: list[grading.EvalResult], show_failures: bool = False) -> None:
    summary = summarize(results)
    print(f"Total questions evaluated: {summary['total_questions']}")
    print("Overall:", summary["overall"])
    print()
    print(f"{'category':40s} {'PASS':>6} {'FAIL':>6} {'UNSUPPORTED':>12} {'NOT_EVALUATED':>14}")
    for cat, counts in summary["by_category"].items():
        print(
            f"{cat:40s} {counts.get('PASS', 0):>6} {counts.get('FAIL', 0):>6} "
            f"{counts.get('UNSUPPORTED', 0):>12} {counts.get('NOT_EVALUATED', 0):>14}"
        )
    if show_failures:
        fails = [r for r in results if r.verdict == "FAIL"]
        print(f"\n--- {len(fails)} FAIL(s) ---")
        for r in fails:
            print(f"  [{r.question_id}] {r.category} / {r.tier}: {r.reason}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--category", choices=sorted(CATEGORY_MODULES), default=None, help="Evaluate only this category (default: all).")
    parser.add_argument("--json-out", default=None, help="Write the full per-question results + summary to this JSON file.")
    parser.add_argument("--show-failures", action="store_true", help="Print every FAIL with its question ID and reason.")
    parser.add_argument(
        "--live-data",
        action="store_true",
        help="Run the opt-in, read-only live-data smoke test instead of the default synthetic evaluation. See module docstring.",
    )
    args = parser.parse_args()

    if args.live_data:
        print("LIVE-DATA MODE: read-only smoke test of 6 business-wide tools against REAL data. No business data is modified.")
        live_results = run_live_data_smoke_test()
        for r in live_results:
            print(r)
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(live_results, indent=2), encoding="utf-8")
        return

    results = run_synthetic(args.category)
    print_report(results, show_failures=args.show_failures)

    if args.json_out:
        payload = {
            "summary": summarize(results),
            "results": [r.__dict__ for r in results],
        }
        Path(args.json_out).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nFull results written to {args.json_out}")


if __name__ == "__main__":
    main()
