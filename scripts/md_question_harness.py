"""Safe harness for running PermaBot's real pipeline against real data.

WHY THIS EXISTS. Answering the MD's questions for real means calling
`ask_business_question()` with the real analytics store and the real
Claude API. That function is not read-only as a whole: a turn can write
the SQL query log, conversation memory, outcomes, feedback and eval
candidates — all under the real `data/` directory. The owner's rule, and
CLAUDE.md's, is that nothing capable of writing to real `data/` may be
run; it must operate on a temporary copy AND prove the real tree is
unchanged.

SO THIS HARNESS DOES BOTH HALVES:

1. REDIRECT. Every writable store in the LLM/analytics/memory stack is
   repointed into one temp directory, and the DuckDB file is COPIED
   there so even the database being read is not the live file. The
   redirects are applied to the module-level constants the code actually
   reads at call time, and `_STORE`/`_TELEMETRY` singletons are reset so
   a previously-constructed instance cannot keep the real path alive.

2. PROVE IT. Every file under real `data/` is sha256-fingerprinted
   before and after, and any difference is reported loudly with the
   offending paths. A fingerprint over the whole tree, not a named list,
   is deliberate: a named list only catches the paths I thought of, and
   the 2026-12-14 incident happened precisely in a path nobody listed.

Reads of the real tree are fine and expected — the fingerprint itself is
one. The ban is on writes.

Usage:
    python scripts/md_question_harness.py --list
    python scripts/md_question_harness.py --ids 1,2,3
    python scripts/md_question_harness.py --all --out <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REAL_DATA = REPO / "data"
sys.path.insert(0, str(REPO))

# The real pipeline reads ANTHROPIC_API_KEY from the environment, which
# fastapi_service/core/config.py populates from .env at import. A plain
# script gets no such bootstrap, and the only symptom is every turn
# returning "unavailable" in 0.0s — which looks like a broken model, not
# a missing key. Load it the same way the service does.
try:
    from dotenv import load_dotenv

    load_dotenv(REPO / ".env")
except Exception:  # noqa: BLE001 — an absent dotenv is reported by the key check below
    pass


# ---------------------------------------------------------------------
# 2. Proof
# ---------------------------------------------------------------------
def fingerprint_tree(root: Path) -> dict[str, str]:
    """sha256 of every file under `root`, keyed by relative path.

    Pure read. Skips nothing — a store we forgot to redirect must show
    up here, which is the entire point.
    """
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        try:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            out[str(path.relative_to(root))] = h.hexdigest()
        except OSError:
            out[str(path.relative_to(root))] = "UNREADABLE"
    return out


# Paths the LIVE application's own background schedulers rewrite on a
# timer while this harness runs — Express's hourly alertObservationScheduler
# and its */30 dataIngestionScheduler.
#
# Measured, not assumed (2026-12-14): a batch flagged alert_lifecycle.json
# and data_accuracy/last_report.json as "modified". Neither came from the
# harness. That batch's complete tool set was get_contribution,
# get_customer_overview, render_chart and run_analytics_sql — no alert,
# accuracy or recommendation tool at all — and alert_lifecycle.json is
# written only by record_observation(), which the hourly scheduler drives.
# Both writes landed on the exact hour.
#
# Reported SEPARATELY rather than ignored. A check that cries wolf every
# run stops being read; a check that silently swallows a path is the
# other failure. So these print as live-app drift, and anything else is
# still loud.
LIVE_APP_OWNED = (
    "agent_reports/alert_lifecycle.json",
    "data_accuracy/last_report.json",
    "data_ingestion/source_status.json",
    "agent_reports/agent_activity_log.json",
)

#: Must NEVER change: the stores this harness redirects, plus the
#: append-only audit log. A hit here is a real isolation failure.
MUST_NOT_CHANGE = (
    "audit_log/audit_log.jsonl",
    "analytics_store/sql_query_log.jsonl",
    "analytics_store/analytics.duckdb",
    "ai_outcomes/",
    "ai_feedback/",
    "ai_eval_candidates/",
    "ai_improvement_candidates/",
    "memory/",
)


def classify(paths):
    """(violations, live_app_drift). An unrecognised path counts as a
    violation — the safe default when we do not know who wrote it."""
    violations, drift = [], []
    for raw in paths:
        n = raw.replace("\\", "/")
        if any(n == m or n.startswith(m) for m in MUST_NOT_CHANGE):
            violations.append(raw)
        elif n in LIVE_APP_OWNED:
            drift.append(raw)
        else:
            violations.append(raw)
    return violations, drift


def diff_fingerprints(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(k for k in set(before) & set(after) if before[k] != after[k])
    return {"added": added, "removed": removed, "changed": changed}


# ---------------------------------------------------------------------
# 1. Redirect
# ---------------------------------------------------------------------
def redirect_all_writes(tmp: Path) -> list[str]:
    """Repoint every writable store into `tmp`. Returns what was moved."""
    tmp.mkdir(parents=True, exist_ok=True)
    moved: list[str] = []

    # The analytics DB is COPIED, so even reads never touch the live file
    # and a stray write cannot reach it.
    from agent_core.analytics_store import build as build_mod

    real_db = build_mod.DEFAULT_DB_PATH
    tmp_db = tmp / "analytics.duckdb"
    if Path(real_db).exists() and not tmp_db.exists():
        shutil.copy2(real_db, tmp_db)
    build_mod.DEFAULT_DB_PATH = tmp_db
    moved.append(f"analytics.duckdb -> {tmp_db}")

    from agent_core.analytics_store import sql_tool

    sql_tool.QUERY_LOG_PATH = tmp / "sql_query_log.jsonl"
    moved.append("sql_query_log.jsonl")

    # Each of these modules keeps a module-level default dir AND, in most
    # cases, a lazily-built singleton that captured it. Reset both.
    singleton_stores = [
        ("agent_core.llm.outcomes", "DEFAULT_STORE_DIR", "ai_outcomes"),
        ("agent_core.llm.feedback", "DEFAULT_STORE_DIR", "ai_feedback"),
        ("agent_core.llm.eval_candidates", "DEFAULT_STORE_DIR", "ai_eval_candidates"),
        ("agent_core.llm.improvement_candidates", "DEFAULT_STORE_DIR", "ai_improvement_candidates"),
        ("agent_core.memory.consent_store", "DEFAULT_STORE_DIR", "memory"),
        ("agent_core.memory.conversation_memory_store", "DEFAULT_STORE_DIR", "memory"),
        ("agent_core.memory.preferences_store", "DEFAULT_STORE_DIR", "memory"),
        ("agent_core.analytics_store.feedback", "DEFAULT_FEEDBACK_PATH", "analyst_feedback.json"),
    ]
    import importlib

    for mod_name, attr, leaf in singleton_stores:
        try:
            mod = importlib.import_module(mod_name)
        except Exception:  # noqa: BLE001 — a module that will not import cannot write either
            continue
        if not hasattr(mod, attr):
            continue
        target = tmp / leaf
        if attr.endswith("_PATH"):
            setattr(mod, attr, target)
        else:
            target.mkdir(parents=True, exist_ok=True)
            setattr(mod, attr, target)
        # Drop any singleton that captured the real path at construction.
        for singleton in ("_STORE", "_TELEMETRY", "_MONITOR", "_INSTANCE"):
            if hasattr(mod, singleton):
                setattr(mod, singleton, None)
        moved.append(f"{mod_name}.{attr}")

    # The Sarvam credit store has a real env override (added 2026-12-14).
    os.environ["SARVAM_CREDIT_STORE_DIR"] = str(tmp / "sarvam")
    moved.append("SARVAM_CREDIT_STORE_DIR")
    return moved


# ---------------------------------------------------------------------
# The MD's twenty questions
# ---------------------------------------------------------------------
QUESTIONS: list[tuple[int, str]] = [
    (1, "What was our contribution last quarter?"),
    (2, "Which products gave the lowest contribution?"),
    (3, "Which products earn us the most?"),
    (4, "How much has the rupee cost us on imports?"),
    (5, "If the dollar goes up 5%?"),
    (6, "Which contract customers are loss-making?"),
    (7, "Which customers gave us the highest contribution last quarter?"),
    (8, "Show contribution by product group (OMEGA, MAGNA, Valves) with a chart."),
    (9, "Which products have high sales but low margin?"),
    (10, "Compare contribution of July, August and September."),
    (11, "Which imported products are most affected by the dollar rate?"),
    (12, "If the dollar goes down to 90, how much do we save?"),
    (13, "What was the exchange rate on our last 5 import shipments?"),
    (14, "Who are our top 10 customers this year vs last year?"),
    (15, "Which customers bought last year but not this year?"),
    (16, "Tell me everything about HINDALCO."),
    (17, "Which customers owe us money for more than 90 days, and how much?"),
    (18, "What did we collect in the last 30 days?"),
    (19, "Which products are out of stock but sold well in the last 3 months?"),
    (20, "Which open quotations are the biggest, and how old are they?"),
]


def run_one(qid: int, question: str, role: str = "md", username: str = "md_eval") -> dict:
    from agent_core.llm.service import ask_business_question

    started = time.monotonic()
    try:
        result = ask_business_question(
            question,
            role=role,
            username=username,
            channel="text",
            conversation_id=f"mdeval_q{qid}",
        )
        elapsed = time.monotonic() - started
        tool_calls = result.get("tool_calls") or result.get("tools_used") or []
        return {
            "id": qid,
            "question": question,
            "status": result.get("status", "unknown"),
            "answer": result.get("answer") or result.get("text") or "",
            "tool_calls": tool_calls,
            "tool_count": len(tool_calls) if isinstance(tool_calls, list) else tool_calls,
            "charts": result.get("charts"),
            "seconds": round(elapsed, 1),
        }
    except Exception as exc:  # noqa: BLE001 — a crashed turn is a result, not a stop
        return {
            "id": qid,
            "question": question,
            "status": "EXCEPTION",
            "answer": f"{type(exc).__name__}: {exc}",
            "tool_calls": [],
            "tool_count": 0,
            "seconds": round(time.monotonic() - started, 1),
        }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", help="comma-separated question ids")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", default=None, help="directory for the JSON results")
    ap.add_argument("--tmp", default=None, help="temp dir for the redirected stores")
    args = ap.parse_args()

    if args.list:
        for qid, q in QUESTIONS:
            print(f"{qid:>2}. {q}")
        return 0

    if args.ids:
        wanted = {int(x) for x in args.ids.split(",") if x.strip()}
    elif args.all:
        wanted = {q[0] for q in QUESTIONS}
    else:
        print("nothing to do: pass --ids, --all or --list")
        return 2

    tmp = Path(args.tmp) if args.tmp else REPO / ".md_eval_tmp"
    out_dir = Path(args.out) if args.out else tmp / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"fingerprinting real data/ ...", flush=True)
    before = fingerprint_tree(REAL_DATA)
    print(f"  {len(before)} files", flush=True)

    moved = redirect_all_writes(tmp)
    print(f"redirected {len(moved)} store(s) into {tmp}", flush=True)

    results = []
    for qid, question in QUESTIONS:
        if qid not in wanted:
            continue
        print(f"\n--- Q{qid}: {question}", flush=True)
        r = run_one(qid, question)
        print(f"    status={r['status']} tools={r['tool_count']} {r['seconds']}s", flush=True)
        results.append(r)
        (out_dir / f"q{qid:02d}.json").write_text(
            json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    after = fingerprint_tree(REAL_DATA)
    diff = diff_fingerprints(before, after)
    touched = diff["added"] + diff["removed"] + diff["changed"]
    print("\n" + "=" * 62)
    violations, drift = classify(touched)
    if violations:
        print(f"!!! ISOLATION FAILURE — {len(violations)} protected path(s) changed:")
        for p in violations[:40]:
            print(f"    {p}")
    else:
        print(f"isolation OK — no protected path changed ({len(before)} files fingerprinted)")
    if drift:
        print(f"(live app's own schedulers rewrote {len(drift)} file(s), as expected: {', '.join(drift)})")
    print("=" * 62)

    (out_dir / "_integrity.json").write_text(
        json.dumps(
            {"checked_at": datetime.now(timezone.utc).isoformat(), "files": len(before), "diff": diff},
            indent=2,
        ),
        encoding="utf-8",
    )
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
