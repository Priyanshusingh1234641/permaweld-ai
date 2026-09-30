"""
Permaweld Auto Backup System
- Daily backup of all Excel files
- Keeps last 30 days backups
- Runs via Windows Task Scheduler
- Manual backup from dashboard

Phase 10.1: also backs up the Smart Features JSON data that Phases 6-9
introduced (daily snapshots, alert acknowledgement/lifecycle records, agent
activity/report logs, safe action records, quotation logs, cross-desk
notifications, kill switch state) under `dynamic/` inside the same zip. See
the AGENT_REPORTS_DIRS / DYNAMIC_FILES comments below and
PHASE10_1_SECURITY_FIX_REPORT.md for the full investigation and reasoning.
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import json
import os
import shutil
import zipfile
from datetime import datetime, timedelta

# ── Paths ─────────────────────────────────────────────────────
BASE_DIR   = r"C:\Users\rajpu\Desktop\permaweld_ai"
BACKUP_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\backups"
LOG_FILE   = r"C:\Users\rajpu\Desktop\permaweld_ai\logs\backup_log.txt"
# Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md E3/D4):
# a genuinely separate physical/logical disk from BACKUP_DIR (both currently
# live on the same C: volume as the source data itself — a single disk
# failure previously destroyed both at once). D: is a real, separate drive
# already present and writable on this machine — confirmed before this
# constant was added, not assumed. If D: is ever unavailable (unplugged,
# different machine), the secondary copy step degrades gracefully (logs a
# warning, does not fail the primary backup) — see _copy_to_secondary().
SECONDARY_BACKUP_DIR = r"D:\PermaweldBackups"

# Files to backup
BACKUP_FILES = [
    r"data\desk1_sales\sales_data.xlsx",
    r"data\desk3_accounts\billing_data.xlsx",
    r"data\desk3_accounts\outstanding_data.xlsx",
    r"data\desk3_accounts\outstanding_entries.xlsx",
    r"data\desk2_tender\tender_data.xlsx",
    r"data\stock\stock_data.xlsx",
    r"data\stock\stock_entries.xlsx",
    r"data\finance\finance_data.xlsx",
    r"users.json",
    r"login_history.json",
]

# ── Smart Features dynamic data (Phase 10.1) ─────────────────────
# agent_core's JSON stores (kill switch, safe action records, activity log,
# alert acknowledgements/lifecycle, daily snapshots) all resolve their
# folder as `Path("data") / "agent_reports"`, relative to whatever the
# running process's cwd happens to be. In this environment that is
# genuinely ambiguous in practice, not just in theory: the real FastAPI
# service runs with cwd=fastapi_service/ (per package.json's "dev:py"
# script), but other invocations over this project's life have written to
# the repo-root copy too — confirmed live by both directories currently
# holding a *different* agent_activity_log.json. Backing up only one would
# silently lose real data, so both are swept for every `*.json` file they
# contain (this also naturally captures the older ad-hoc
# `report_*.json` health-check files already sitting in the root copy —
# these are exactly the "agent reports" category, just predating the
# named-store convention).
AGENT_REPORTS_DIRS = {
    "agent_reports_root": os.path.join(BASE_DIR, "data", "agent_reports"),
    "agent_reports_fastapi": os.path.join(BASE_DIR, "fastapi_service", "data", "agent_reports"),
    # Phase 44 — found via the production-readiness backup audit: three
    # authoritative JSON stores agent_core actually writes to were never
    # covered by any entry here or in DYNAMIC_FILES, so they were silently
    # excluded from every backup ever taken:
    #   - agent_core/customer_identity/store.py's DEFAULT_STORE_DIR
    #     (confirmed holding a real 1.1MB customer_identity_store.json —
    #     the safety-critical VERIFIED/MATCH_REVIEW_REQUIRED/CONFLICT/
    #     UNMATCHED canonical record data every phase's rules treat as
    #     sacrosanct)
    #   - agent_core/learning/observations.py's DEFAULT_STORE_DIR
    #     (confirmed holding real data)
    #   - agent_core/learning/model_registry.py's DEFAULT_STORE_DIR (empty
    #     today, but an established store a future write would silently
    #     miss without this entry)
    # Same sweep-a-directory-of-*.json pattern as the two entries above —
    # no new backup logic, just registering the directories that were
    # missing.
    "customer_identity": os.path.join(BASE_DIR, "data", "customer_identity"),
    "learning_observations": os.path.join(BASE_DIR, "data", "learning_observations"),
    "model_registry": os.path.join(BASE_DIR, "data", "model_registry"),
    # Phase 46 — agent_core/llm/feedback.py's new AiFeedbackStore
    # (Section 5's operational user-acceptance feedback). Registered
    # immediately alongside the store's own introduction, rather than
    # risking the exact same silent-backup-gap Phase 44 found and fixed
    # for the three entries above.
    "ai_feedback": os.path.join(BASE_DIR, "data", "ai_feedback"),
    # Phase 47 — agent_core/tally_history/store.py's TallyHistoricalStore
    # (the append-only real-Tally-data record). Registered before this
    # phase's first live sync, so the very first real Tally history ever
    # written is covered by backup from the start, not discovered missing
    # after the fact the way the three Phase 44 entries above were.
    "tally_history": os.path.join(BASE_DIR, "data", "tally_history"),
    # Phase 48 — agent_core/llm/improvement_candidates.py's
    # ImprovementCandidateStore (Section 11-13's human-approved AI
    # improvement lifecycle). Registered alongside the store's own
    # introduction, same reasoning as the Phase 46/47 entries above.
    "ai_improvement_candidates": os.path.join(BASE_DIR, "data", "ai_improvement_candidates"),
    # Phase 51 — agent_core/llm/outcomes.py's OutcomeStore (Section 4-5's
    # human-recorded real business outcomes for AI interactions).
    # Registered alongside the store's own introduction, same reasoning as
    # the Phase 46/47/48 entries above.
    "ai_outcomes": os.path.join(BASE_DIR, "data", "ai_outcomes"),
}

# Fixed-path dynamic files: each has exactly one real, known location.
DYNAMIC_FILES = {
    # The authoritative quotation log (same data GET /quotation/history
    # serves). Deliberately NOT the generated PDF files that live alongside
    # it in data/quotations/ — those are presentation output derived from
    # this log, not the record itself, and can grow without bound; excluded
    # for the same reason build artifacts are excluded.
    "quotations/quote_log.json": os.path.join(BASE_DIR, "data", "quotations", "quote_log.json"),
    "quote_counter.json": os.path.join(BASE_DIR, "data", "quote_counter.json"),
    # agent_core/actions/action_types.py's documented cross-desk notification file.
    "cross_desk_notifications.json": os.path.join(BASE_DIR, "data", "cross_desk_notifications.json"),
}
# Approval Engine records are intentionally absent from DYNAMIC_FILES:
# agent_core/approval/approval_engine.py is in-memory only by design — there
# is no file on disk for this category to back up, confirmed by reading the
# module. Nothing is silently missing here; it genuinely does not exist.

# Defense in depth for "never blindly back up secrets": even though none of
# these currently live inside the directories swept above, any file with
# one of these names is skipped if it were ever found there.
NEVER_BACKUP_NAMES = {".env", "credentials.json", "token.json"}

os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)


def log(msg: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    try:
        print(line)
    except UnicodeEncodeError:
        # Phase 44 — found via a real backup run in this environment:
        # sys.stdout.encoding resolves to cp1252 here (a bare
        # `python backup_system.py` invocation — exactly how this module's
        # own docstring says Windows Task Scheduler runs it), and the
        # non-ASCII status characters used throughout this file crash
        # print() with UnicodeEncodeError before a single file is backed
        # up — the scheduled nightly backup would silently never run. The
        # on-disk log file below already uses encoding="utf-8" and is
        # unaffected; only the console stream needs a safe fallback.
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(encoding, errors="replace").decode(encoding))
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _sweep_agent_reports_dir(zip_prefix: str, dir_path: str, backup_path: str,
                              backed_up: list, failed: list, skipped: list):
    """Copy every *.json file in one agent_reports candidate directory into
    backup_path/dynamic/<zip_prefix>/. Missing directory is not an error —
    it just means that Smart Feature hasn't written anything yet here."""
    if not os.path.isdir(dir_path):
        skipped.append(f"dynamic/{zip_prefix}/ (directory not present)")
        return

    dst_dir = os.path.join(backup_path, "dynamic", zip_prefix)
    for fname in sorted(os.listdir(dir_path)):
        if not fname.endswith(".json") or fname in NEVER_BACKUP_NAMES:
            continue
        src = os.path.join(dir_path, fname)
        if not os.path.isfile(src):
            continue
        rel = f"dynamic/{zip_prefix}/{fname}"
        try:
            os.makedirs(dst_dir, exist_ok=True)
            shutil.copy2(src, os.path.join(dst_dir, fname))
            size = os.path.getsize(src) / 1024
            log(f"  ✅ Backed up: {rel} ({size:.1f} KB)")
            backed_up.append(rel)
        except Exception as e:
            log(f"  ❌ Failed: {rel} — {e}")
            failed.append(rel)


def _backup_fixed_dynamic_files(backup_path: str, backed_up: list, failed: list, skipped: list):
    """Copy each single-location Smart Feature file (quotation log, quote
    counter, cross-desk notifications) into backup_path/dynamic/."""
    for rel_zip_path, src in DYNAMIC_FILES.items():
        rel = f"dynamic/{rel_zip_path}"
        if not os.path.exists(src):
            log(f"  SKIP (not found): {rel}")
            skipped.append(rel)
            continue
        dst = os.path.join(backup_path, "dynamic", rel_zip_path)
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            size = os.path.getsize(src) / 1024
            log(f"  ✅ Backed up: {rel} ({size:.1f} KB)")
            backed_up.append(rel)
        except Exception as e:
            log(f"  ❌ Failed: {rel} — {e}")
            failed.append(rel)


def run_backup(backup_type: str = "auto") -> dict:
    """
    Run backup — copies all Excel files to backup folder
    Returns: dict with status, files_backed_up, zip_path
    """
    timestamp  = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name= f"Permaweld_Backup_{backup_type}_{timestamp}"
    backup_path= os.path.join(BACKUP_DIR, backup_name)
    os.makedirs(backup_path, exist_ok=True)

    log(f"Starting {backup_type} backup → {backup_name}")

    backed_up = []
    failed    = []
    skipped   = []  # missing/optional — not a failure, just not present to back up

    for rel_path in BACKUP_FILES:
        src = os.path.join(BASE_DIR, rel_path)
        if not os.path.exists(src):
            log(f"  SKIP (not found): {rel_path}")
            skipped.append(rel_path)
            continue

        # Create subdirectory in backup
        dst_dir = os.path.join(backup_path, os.path.dirname(rel_path))
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(backup_path, rel_path)

        try:
            shutil.copy2(src, dst)
            size = os.path.getsize(src) / 1024  # KB
            log(f"  ✅ Backed up: {rel_path} ({size:.1f} KB)")
            backed_up.append(rel_path)
        except Exception as e:
            log(f"  ❌ Failed: {rel_path} — {e}")
            failed.append(rel_path)

    # Phase 10.1: Smart Features dynamic data (see AGENT_REPORTS_DIRS /
    # DYNAMIC_FILES above). Same backed_up/failed/skipped lists — every
    # entry is prefixed "dynamic/..." so the manifest below can tell the
    # two categories apart without a second pass.
    for zip_prefix, dir_path in AGENT_REPORTS_DIRS.items():
        _sweep_agent_reports_dir(zip_prefix, dir_path, backup_path, backed_up, failed, skipped)
    _backup_fixed_dynamic_files(backup_path, backed_up, failed, skipped)

    # Manifest — an explicit, honest record of what this specific backup
    # actually contains, written into the zip itself so a restore (possibly
    # months later, possibly by someone else) doesn't have to guess.
    manifest = {
        "backup_name": backup_name,
        "timestamp": timestamp,
        "included": backed_up,
        "skipped_not_found": skipped,
        "failed": failed,
        "excluded_by_design": [
            "credentials.json, token.json, .env — secrets, never backed up",
            "node_modules, build artifacts, caches, logs, temp files — out of scope",
            "data/quotations/*.pdf — generated presentation output derived from quote_log.json, not the authoritative record",
            "Approval Engine records — in-memory only by design, nothing persisted on disk to back up",
        ],
    }
    try:
        with open(os.path.join(backup_path, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
    except Exception as e:
        log(f"  ⚠️ Could not write manifest.json: {e}")

    # Create ZIP
    zip_path = backup_path + ".zip"
    zip_verified = False
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(backup_path):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname   = os.path.relpath(file_path, backup_path)
                    zf.write(file_path, arcname)

        # Remove unzipped folder
        shutil.rmtree(backup_path)
        zip_size = os.path.getsize(zip_path) / 1024  # KB
        log(f"✅ ZIP created: {os.path.basename(zip_path)} ({zip_size:.1f} KB)")

        # PRODUCTION_READINESS_AUDIT.md D4/E3 — a backup that was never
        # confirmed readable is not a backup, it's a hope. testzip() reads
        # every member's CRC and returns the name of the first corrupt
        # member (or None if every member is intact) — this is a real
        # integrity check, not a re-statement that the file exists.
        with zipfile.ZipFile(zip_path, "r") as zf_check:
            bad_member = zf_check.testzip()
        if bad_member is not None:
            log(f"❌ ZIP FAILED INTEGRITY CHECK: member {bad_member!r} is corrupt in {os.path.basename(zip_path)}")
            failed.append(f"ZIP_INTEGRITY:{bad_member}")
        else:
            zip_verified = True
            log(f"✅ ZIP integrity verified: {os.path.basename(zip_path)} ({len(zf_check.namelist())} member(s), testzip passed)")
    except Exception as e:
        log(f"❌ ZIP error: {e}")
        zip_path = backup_path  # fallback to folder

    # PRODUCTION_READINESS_AUDIT.md E3 — copy the verified zip to a
    # genuinely separate disk (see SECONDARY_BACKUP_DIR comment above).
    # Never the only copy's source of truth for restore — this is purely
    # additive protection against the primary disk failing; the original
    # zip under BACKUP_DIR is untouched either way.
    secondary_copied = _copy_to_secondary(zip_path) if zip_verified else False

    # Clean old backups — calendar-based retention (see clean_old_backups'
    # own docstring for why this changed from a raw run-count).
    cleaned = clean_old_backups(days=30)
    cleaned_secondary = clean_old_backups(days=30, backup_dir=SECONDARY_BACKUP_DIR) if os.path.isdir(SECONDARY_BACKUP_DIR) else 0

    result = {
        "status":       "success" if (not failed and zip_verified) else "partial",
        "backup_name":  backup_name,
        "zip_path":     zip_path,
        "zip_verified": zip_verified,
        "secondary_copied": secondary_copied,
        "secondary_dir": SECONDARY_BACKUP_DIR,
        "files_backed_up": len(backed_up),
        "files_failed":    len(failed),
        "backed_up":    backed_up,
        "failed":       failed,
        "skipped":      skipped,
        "manifest":     manifest,
        "cleaned":      cleaned,
        "cleaned_secondary": cleaned_secondary,
        "timestamp":    timestamp,
    }

    log(
        f"Backup complete: {len(backed_up)} files | {len(failed)} failed | {len(skipped)} skipped (not found) | "
        f"zip_verified={zip_verified} | secondary_copied={secondary_copied} | "
        f"{cleaned} old primary + {cleaned_secondary} old secondary backups removed"
    )
    return result


def _copy_to_secondary(zip_path: str) -> bool:
    """Best-effort copy of one verified backup zip to SECONDARY_BACKUP_DIR
    (a separate disk). Never raises — a missing/unavailable secondary disk
    degrades to a logged warning, exactly like this codebase's existing
    Tally/AI-unavailable degradation pattern, since the primary backup on
    BACKUP_DIR must still succeed on its own regardless of this step."""
    if not os.path.isfile(zip_path):
        return False
    try:
        os.makedirs(SECONDARY_BACKUP_DIR, exist_ok=True)
        dst = os.path.join(SECONDARY_BACKUP_DIR, os.path.basename(zip_path))
        shutil.copy2(zip_path, dst)
        log(f"✅ Copied to secondary disk: {dst}")
        return True
    except Exception as e:
        log(f"⚠️ Could not copy to secondary disk ({SECONDARY_BACKUP_DIR}): {e} — primary backup on {BACKUP_DIR} is unaffected.")
        return False


def clean_old_backups(days: int = 30, backup_dir: str = None) -> int:
    """Remove backups older than `days` CALENDAR days.

    PRODUCTION_READINESS_AUDIT.md E4 — this previously kept the most recent
    `keep` backups by RUN COUNT, not by calendar age, despite this file's
    own docstring and setup_backup_scheduler.bat both documenting "30 days."
    A burst of test/audit-triggered runs (this environment has real
    evidence of 6 backups created within one hour) could crowd out and
    delete the single oldest real backup well before 30 calendar days
    actually passed. This now does exactly what it always claimed to do:
    remove anything older than `days`, regardless of how many backups
    exist in between."""
    target_dir = backup_dir or BACKUP_DIR
    try:
        if not os.path.isdir(target_dir):
            return 0
        cutoff = datetime.now().timestamp() - (days * 86400)
        removed = 0
        for f in os.listdir(target_dir):
            if not f.startswith("Permaweld_Backup_"):
                continue
            full_path = os.path.join(target_dir, f)
            if not (f.endswith(".zip") or os.path.isdir(full_path)):
                continue
            mtime = os.path.getmtime(full_path)
            if mtime >= cutoff:
                continue  # newer than the retention window — keep
            try:
                if os.path.isdir(full_path):
                    shutil.rmtree(full_path)
                else:
                    os.remove(full_path)
                removed += 1
                log(f"  🗑️ Removed backup older than {days} days: {os.path.basename(full_path)} (from {target_dir})")
            except Exception as e:
                log(f"  ❌ Could not remove {full_path}: {e}")

        return removed
    except Exception as e:
        log(f"Clean error: {e}")
        return 0


def list_backups() -> list:
    """List all available backups"""
    backups = []
    try:
        for f in os.listdir(BACKUP_DIR):
            if f.startswith("Permaweld_Backup_"):
                full_path = os.path.join(BACKUP_DIR, f)
                size_kb   = os.path.getsize(full_path) / 1024
                mtime     = datetime.fromtimestamp(os.path.getmtime(full_path))
                btype     = "auto" if "_auto_" in f else "manual"
                backups.append({
                    "name":      f,
                    "path":      full_path,
                    "size_kb":   round(size_kb, 1),
                    "date":      mtime.strftime("%d-%b-%Y"),
                    "time":      mtime.strftime("%I:%M %p"),
                    "timestamp": mtime,
                    "type":      btype,
                })
        backups.sort(key=lambda x: x["timestamp"], reverse=True)
    except Exception as e:
        log(f"List error: {e}")
    return backups


def restore_backup(zip_path: str, dest_dir: str = None) -> dict:
    """Restore files from a backup ZIP.

    `dest_dir` (PRODUCTION_READINESS_AUDIT.md remediation — "perform a safe
    restore test using an isolated test destination, never overwrite live
    business data during testing") defaults to None, which preserves the
    exact original behavior: write into the real BASE_DIR. Passing a
    different, empty scratch directory redirects EVERY write this function
    makes — BACKUP_FILES, every AGENT_REPORTS_DIRS entry, every
    DYNAMIC_FILES entry — into that directory instead, so a restore can be
    fully exercised (extraction, every copy step, every result code path)
    without touching a single real file. The default (real) behavior is
    completely unchanged for every existing caller that doesn't pass this."""
    result = {"status": "failed", "restored": [], "failed": [], "skipped": []}
    effective_dest = dest_dir or BASE_DIR
    try:
        if not os.path.exists(zip_path):
            return {"status": "failed", "error": "Backup file not found"}

        # Extract to temp folder
        temp_dir = os.path.join(BACKUP_DIR, "temp_restore")
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        os.makedirs(temp_dir)

        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(temp_dir)

        # Copy files back — unchanged behavior: a static file absent from
        # this particular backup is recorded in "failed" (same semantics
        # this function always had).
        for rel_path in BACKUP_FILES:
            src = os.path.join(temp_dir, rel_path)
            dst = os.path.join(effective_dest, rel_path)
            if os.path.exists(src):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                result["restored"].append(rel_path)
                log(f"  ✅ Restored: {rel_path} -> {dst}")
            else:
                result["failed"].append(rel_path)

        # Phase 10.1: Smart Features dynamic data. A missing dynamic/
        # folder or file just means this particular backup predates Phase
        # 10.1, or that Smart Feature genuinely had nothing recorded yet at
        # backup time — recorded in "skipped", not "failed".
        for zip_prefix, real_dir_abs in AGENT_REPORTS_DIRS.items():
            real_dir = os.path.join(effective_dest, os.path.relpath(real_dir_abs, BASE_DIR)) if dest_dir else real_dir_abs
            src_dir = os.path.join(temp_dir, "dynamic", zip_prefix)
            if not os.path.isdir(src_dir):
                result["skipped"].append(f"dynamic/{zip_prefix}/ (not present in this backup)")
                continue
            for fname in sorted(os.listdir(src_dir)):
                src = os.path.join(src_dir, fname)
                if not os.path.isfile(src):
                    continue
                rel = f"dynamic/{zip_prefix}/{fname}"
                try:
                    os.makedirs(real_dir, exist_ok=True)
                    shutil.copy2(src, os.path.join(real_dir, fname))
                    result["restored"].append(rel)
                    log(f"  ✅ Restored: {rel}")
                except Exception as e:
                    result["failed"].append(rel)
                    log(f"  ❌ Could not restore {rel}: {e}")

        for rel_zip_path, real_dst_abs in DYNAMIC_FILES.items():
            real_dst = os.path.join(effective_dest, os.path.relpath(real_dst_abs, BASE_DIR)) if dest_dir else real_dst_abs
            rel = f"dynamic/{rel_zip_path}"
            src = os.path.join(temp_dir, "dynamic", rel_zip_path)
            if not os.path.exists(src):
                result["skipped"].append(f"{rel} (not present in this backup)")
                continue
            try:
                os.makedirs(os.path.dirname(real_dst), exist_ok=True)
                shutil.copy2(src, real_dst)
                result["restored"].append(rel)
                log(f"  ✅ Restored: {rel} -> {real_dst}")
            except Exception as e:
                result["failed"].append(rel)
                log(f"  ❌ Could not restore {rel}: {e}")

        # Cleanup temp
        shutil.rmtree(temp_dir)
        result["status"] = "success" if not result["failed"] else "partial"
        log(f"Restore complete: {len(result['restored'])} files restored, {len(result['skipped'])} skipped, {len(result['failed'])} failed")

    except Exception as e:
        result["error"] = str(e)
        log(f"Restore error: {e}")

    return result


def get_backup_stats() -> dict:
    """Get backup statistics"""
    backups = list_backups()
    if not backups:
        return {
            "total_backups":  0,
            "latest_backup":  "Never",
            "oldest_backup":  "N/A",
            "total_size_mb":  0,
            "auto_count":     0,
            "manual_count":   0,
        }

    total_size = sum(b["size_kb"] for b in backups) / 1024  # MB
    auto_count   = len([b for b in backups if b["type"] == "auto"])
    manual_count = len([b for b in backups if b["type"] == "manual"])

    return {
        "total_backups":  len(backups),
        "latest_backup":  f"{backups[0]['date']} {backups[0]['time']}",
        "oldest_backup":  f"{backups[-1]['date']}",
        "total_size_mb":  round(total_size, 1),
        "auto_count":     auto_count,
        "manual_count":   manual_count,
    }


if __name__ == "__main__":
    print("Running Permaweld Auto Backup...")
    result = run_backup(backup_type="auto")
    print(f"\nResult: {result['status'].upper()}")
    print(f"Files backed up: {result['files_backed_up']}")
    print(f"ZIP: {result['zip_path']}")