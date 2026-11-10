"""Stock Manager daily Excel report — read-only email auto-fetch.

MASTER TASK v3, Stock Manager Excel ingestion STEP 3. Standalone
script matching scripts/stock_manager_folder_watcher.py's own
convention (run periodically via Windows Task Scheduler, not an
in-process scheduler) — scheduled for AFTER the usual morning arrival
time once enabled.

BUILT BUT DISABLED: agent_core.stock_manager_reports.email_ingest.
fetch_new_reports() itself refuses to open any connection at all
unless EMAIL_INGEST_ENABLED=true in .env — this script is safe to
register as a Scheduled Task today; it will no-op until the owner
explicitly turns the feature on, and should stay in EMAIL_INGEST_
DRY_RUN=true (the default) for at least one real run before that is
also turned off.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

LOG_FILE = BASE_DIR / "logs" / "stock_manager_email_fetch_log.txt"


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


if __name__ == "__main__":
    from agent_core.stock_manager_reports.email_ingest import fetch_new_reports

    result = fetch_new_reports()
    log(json.dumps(result, default=str))
    if result["status"] == "disabled":
        log("Email auto-fetch is disabled (EMAIL_INGEST_ENABLED is not 'true' in .env) — no connection was made.")
    elif result["status"] == "OK":
        log(
            f"Run complete: {result['messages_from_sender']} message(s) from the allowed sender, "
            f"{len(result['ingested'])} ingested, {len(result['dry_run_preview'])} dry-run preview item(s), "
            f"{result['skipped_subject_mismatch']} skipped on subject mismatch."
        )
