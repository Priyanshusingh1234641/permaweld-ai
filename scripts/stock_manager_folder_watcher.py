"""Stock Manager daily Excel report — watched-folder ingestion.

MASTER TASK v3, Stock Manager Excel ingestion STEP 2. Scans
data/incoming/stock_manager/ (the folder manju@permaweld.com's morning
email attachments land in, once Step 3's auto-fetch is enabled — or
where anyone drops a copy manually in the meantime) for .xlsx files not
yet successfully ingested, and calls the SAME agent_core.stock_manager_
reports.ingestion.ingest_report() the upload page uses — one real
ingestion code path, matching this codebase's existing health_monitor.py
pattern of a standalone script run periodically via Windows Task
Scheduler, rather than an in-process scheduler inside FastAPI/uvicorn.

Read-only toward the watched folder itself: a source file is only ever
read, never deleted, moved, or renamed — same discipline this whole
initiative applies to Tally. Idempotent and safe to run as often as
desired: a file already successfully ingested at its current
mtime+size is skipped on later runs (ingest_report() itself is also
idempotent, so a redundant re-run would just be wasted work, not a
correctness problem); a file that previously failed validation is
retried only if it has changed since (a fixed/replaced file), not on
every single poll.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

WATCH_DIR = BASE_DIR / "data" / "incoming" / "stock_manager"
STATE_FILE = BASE_DIR / "data" / "stock_manager_reports" / "_watcher_state.json"
LOG_FILE = BASE_DIR / "logs" / "stock_manager_folder_watcher_log.txt"


def log(msg: str) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    try:
        print(line)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(encoding, errors="replace").decode(encoding))
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_state(state: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False, default=str)
    tmp.replace(path)


def _candidate_files(watch_dir: Path) -> list[Path]:
    if not watch_dir.exists():
        return []
    # "~$..." is Excel's own lock file for a workbook currently open on
    # someone's desktop — never a real report, and reading it mid-write
    # would be unreliable even if it were.
    return sorted(p for p in watch_dir.glob("*.xlsx") if not p.name.startswith("~$"))


def run_once(watch_dir: Path | None = None, state_file: Path | None = None) -> dict[str, Any]:
    """Scans the watched folder once. Returns a summary: which files were
    newly ingested, which were skipped (already ingested at this
    mtime+size), and which failed validation (with the real reason —
    never silently dropped)."""
    from agent_core.stock_manager_reports.ingestion import ingest_report
    from agent_core.stock_manager_reports.validation import StockManagerFormatError

    watch_dir = watch_dir or WATCH_DIR
    state_file_path = state_file or STATE_FILE
    state = _load_state(state_file_path)
    files = _candidate_files(watch_dir)

    ingested: list[dict[str, Any]] = []
    skipped: list[str] = []
    failed: list[dict[str, str]] = []

    for path in files:
        stat = path.stat()
        fingerprint = f"{stat.st_mtime_ns}:{stat.st_size}"
        prior = state.get(path.name)
        if prior is not None and prior.get("fingerprint") == fingerprint:
            skipped.append(path.name)
            continue

        try:
            result = ingest_report(str(path), source_file_name=path.name, uploaded_by="folder_watcher")
        except StockManagerFormatError as exc:
            reason = str(exc)
            state[path.name] = {"fingerprint": fingerprint, "status": "rejected", "reason": reason}
            failed.append({"file": path.name, "reason": reason})
            log(f"REJECTED {path.name}: {reason}")
            continue

        state[path.name] = {"fingerprint": fingerprint, "status": "ingested", "report_date": result["report_date"]}
        ingested.append({"file": path.name, **result})
        log(f"INGESTED {path.name} -> report_date={result['report_date']} "
            f"stock_items={result['stock_item_count']} dispatch_new={result['dispatch_new']}")

    _save_state(state, state_file_path)

    if not files:
        log(f"No .xlsx files found in {watch_dir}")

    return {"ingested": ingested, "skipped": skipped, "failed": failed}


if __name__ == "__main__":
    summary = run_once()
    log(f"Run complete: {len(summary['ingested'])} ingested, {len(summary['skipped'])} skipped, {len(summary['failed'])} failed")
