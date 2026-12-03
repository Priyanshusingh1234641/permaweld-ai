"""One-off correction (2026-12-03) — fixes the actor misattribution caused
by the login-picker bug (fixed in commit 5b9b939): every real person except
Priyanshu showed greyed out in the "Who are you?" picker, so Lijo (desk1)
and Mani (desk2) picked Priyanshu instead of their own names while it was
broken. CORRECTIONS below is the exact set Priyanshu confirmed directly
with Mani and Lijo — never guessed or inferred.

Two things happen per confirmed record, and ONLY per confirmed record:
  1. An append-only "quotation.actor_corrected" entry is written to the
     real hash-chained audit log (agent_core/integrations/audit_log.py).
     This never edits, reorders, or removes a past entry — it is a new
     line appended after whatever is currently last, same as every other
     audit write this app makes.
  2. The record's own person-level `last_edited_by` field in
     quote_log.json is corrected to the real person. The role-level
     `saved_by` field is left untouched — desk1 genuinely is Lijo's real
     role and desk2 genuinely is Mani's, so that field was never wrong.

Some of the records below were renumbered one or more times while being
edited (e.g. Q-27 -> Q-28 -> Q-29 -> Q-30 -> Q-31 is ONE record, not five);
`original_seqs` lists every audit-log entry seq this correction covers, and
`quote_no` is always the record's CURRENT (final) number.

Safety: the entire data/quotations/ directory (quote_log.json AND every
PDF in it) is copied to backups/quotation_actor_correction_<timestamp>/
before anything is written — same convention as
backfill_quotation_saved_by.py. Each correction's audit entry and its
quote_log.json field write happen as one step before moving to the next
record, so a crash partway through never leaves an audit entry whose
field change didn't actually happen (or vice versa).
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

QUOTATIONS_DIR = os.path.join(REPO_ROOT, "data", "quotations")
QUOTE_LOG = os.path.join(QUOTATIONS_DIR, "quote_log.json")
BACKUP_ROOT = os.path.join(REPO_ROOT, "backups")

REASON = (
    "Name not selectable in picker on 2026-12-03 (login-picker bug, "
    "fixed in commit 5b9b939); confirmed by Priyanshu after checking "
    "directly with the real person."
)

# Confirmed 2026-12-03. Q-001 (Priyanshu's own real testing) is deliberately
# NOT listed here — its actor was already correct.
CORRECTIONS: list[dict] = [
    {"quote_no": "QP-04/04/2026", "corrected_actor": "desk1 (desk1) - Lijo", "original_seqs": [114]},
    {"quote_no": "QP-05/04/2026", "corrected_actor": "desk1 (desk1) - Lijo", "original_seqs": [115, 116, 124]},
    {
        "quote_no": "QP-06/04/2026",
        "corrected_actor": "desk1 (desk1) - Lijo",
        "original_seqs": [117, 118, 119],
        "note": "created as QP-06/12/2026 (seq 117), renumbered to QP-06/04/2026 in the same session (seq 118)",
    },
    {"quote_no": "Q-24", "corrected_actor": "desk2 (desk2) - Mani", "original_seqs": [151]},
    {"quote_no": "Q-25", "corrected_actor": "desk2 (desk2) - Mani", "original_seqs": [152]},
    {"quote_no": "Q-26", "corrected_actor": "desk2 (desk2) - Mani", "original_seqs": [153, 154]},
    {
        "quote_no": "Q-31",
        "corrected_actor": "desk2 (desk2) - Mani",
        "original_seqs": [155, 156, 157, 158, 159, 160, 161, 162, 163],
        "note": "same record renumbered in sequence Q-27 -> Q-28 -> Q-29 -> Q-30 -> Q-31 across these seqs",
    },
]


def apply_correction(log: list[dict], quote_no: str, corrected_actor: str) -> str | None:
    """Finds the record by quote_no and updates last_edited_by in place.
    Returns the record's PRIOR last_edited_by for the audit entry, or
    None if no record with that quote_no exists (never invents one)."""
    for entry in log:
        if entry.get("quote_no") == quote_no:
            old_actor = entry.get("last_edited_by")
            entry["last_edited_by"] = corrected_actor
            return old_actor
    return None


def main() -> None:
    from agent_core.integrations.audit_log import record_decision

    if not os.path.exists(QUOTE_LOG):
        print(f"No quote_log.json at {QUOTE_LOG} — nothing to correct.")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(BACKUP_ROOT, f"quotation_actor_correction_{timestamp}")
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    shutil.copytree(QUOTATIONS_DIR, backup_dir)
    print(f"Backed up {QUOTATIONS_DIR} -> {backup_dir}\n")

    applied: list[tuple[str, str | None, str, int]] = []
    missing: list[str] = []

    for correction in CORRECTIONS:
        with open(QUOTE_LOG, encoding="utf-8") as f:
            log = json.load(f)

        old_actor = apply_correction(log, correction["quote_no"], correction["corrected_actor"])
        if old_actor is None:
            missing.append(correction["quote_no"])
            continue

        entry = record_decision(
            "quotation",
            correction["quote_no"],
            "actor_corrected",
            "system (Priyanshu)",
            reason=REASON,
            extra={
                "original_actor": old_actor,
                "corrected_actor": correction["corrected_actor"],
                "original_seqs": correction["original_seqs"],
                "confirmed_by": "Priyanshu",
                **({"note": correction["note"]} if "note" in correction else {}),
            },
        )

        with open(QUOTE_LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2)

        applied.append((correction["quote_no"], old_actor, correction["corrected_actor"], entry["seq"]))
        print(f"CORRECTED {correction['quote_no']}: last_edited_by '{old_actor}' -> '{correction['corrected_actor']}' (audit seq {entry['seq']})")

    print(f"\n{len(applied)} record(s) corrected.")
    if missing:
        print(f"{len(missing)} quote_no(s) from CORRECTIONS not found in quote_log.json — left untouched:")
        for q in missing:
            print(f"  - {q}")


if __name__ == "__main__":
    main()
