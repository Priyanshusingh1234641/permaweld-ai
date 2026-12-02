"""One-off migration (2026-12-02) — backfills `saved_by` on quote_log.json
entries that predate quotation.routes.ts actually stamping it from the
real session (see the quotation save/edit rework).

Ownership is inferred ONLY from a pre-existing, reliable source: the
audit log's own "rfq.approved" entries, which already recorded the real
decided_by for any quotation finalized through the RFQ-approval flow
(only md can approve, so that decided_by IS the real owner). Any entry
this can't resolve that way is left exactly as-is and printed at the end
— never guessed.

Safety: the entire data/quotations/ directory (quote_log.json AND every
PDF in it) is copied to backups/quotation_backfill_<timestamp>/ before
anything is written. No other file is touched; .env is never read or
written; nothing here sends an email or any other notification.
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
AUDIT_LOG = os.path.join(REPO_ROOT, "data", "audit_log", "audit_log.jsonl")
BACKUP_ROOT = os.path.join(REPO_ROOT, "backups")


def _load_audit_quote_owners() -> dict[str, str]:
    """quote_no -> decided_by, from rfq.approved audit entries only —
    the one pre-existing record of a real human owning a quotation
    before saved_by was ever reliably stamped. (rfq.rejected entries
    never produce a quotation, so they carry no quote_no to use.)"""
    owners: dict[str, str] = {}
    if not os.path.exists(AUDIT_LOG):
        return owners
    with open(AUDIT_LOG, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("action") == "rfq.approved":
                quote_no = (entry.get("details") or {}).get("quote_no")
                if quote_no:
                    owners[quote_no] = entry.get("actor") or "md"
    return owners


def main() -> None:
    if not os.path.exists(QUOTE_LOG):
        print(f"No quote_log.json at {QUOTE_LOG} — nothing to backfill.")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(BACKUP_ROOT, f"quotation_backfill_{timestamp}")
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    shutil.copytree(QUOTATIONS_DIR, backup_dir)
    print(f"Backed up {QUOTATIONS_DIR} -> {backup_dir}\n")

    with open(QUOTE_LOG, encoding="utf-8") as f:
        log = json.load(f)

    audit_owners = _load_audit_quote_owners()

    resolved: list[str] = []
    unresolved: list[str] = []
    for entry in log:
        if entry.get("saved_by"):
            continue
        quote_no = entry.get("quote_no")
        owner = audit_owners.get(quote_no)
        if owner:
            print(f"BACKFILL {quote_no}: saved_by '' -> '{owner}' (from audit_log.jsonl rfq.approved)")
            entry["saved_by"] = owner
            resolved.append(quote_no)
        else:
            unresolved.append(quote_no)

    if resolved:
        with open(QUOTE_LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2)
        print(f"\nWrote {len(resolved)} backfilled entries to {QUOTE_LOG}")
    else:
        print("No entries could be backfilled from the audit log — quote_log.json left unchanged.")

    if unresolved:
        print(f"\n{len(unresolved)} quotation(s) could NOT be reliably backfilled (no audit trail of a real owner).")
        print("Left with saved_by \"\" — restricted to md-only view/edit until a real owner is confirmed:")
        for q in unresolved:
            print(f"  - {q}")
    else:
        print("\nEvery quotation now has a saved_by.")


if __name__ == "__main__":
    main()
