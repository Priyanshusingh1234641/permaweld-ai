"""One-off migration: re-file voucher records under the new stable key.

`keys._VOUCHER_STABLE_FIELDS` gained `source_company` on 2026-12-12 (see
that file's own note for the two real bugs it fixes). Every voucher
record already in the store was keyed WITHOUT it, so until they are
re-filed the next ingestion computes the new key, fails to find it, and
appends a SECOND record for every voucher already stored — doubling
sales, receipts, payments and journals.

This script does exactly one thing: `store.rekey_records()` over the
eight SUMMARY voucher entity types. Nothing but each record's key
changes — `data`, `ingested_at`, `source` and `schema_version` are
carried over untouched, so no figure is recomputed and nothing is
double-counted.

The `*_detail` entity types are deliberately NOT migrated:
`business_unit_classification` and `gst_detail` reference detail records
by `source_stable_key`, and rekeying those would orphan every such
reference. Verified before writing this that no derived record
references a summary voucher key.

Usage:

    python scripts/migrate_voucher_stable_keys.py --dry-run   # plan only
    python scripts/migrate_voucher_stable_keys.py --backup-dir data/tally_history/backups/pre_voucher_rekey_2026-12-12

`--backup-dir` is REQUIRED for a real run and must already contain a
copy of `tally_historical_store.json`: this edits 9,000+ records in a
single file and a verified backup is the only way back. The script
refuses to run without one, and verifies the backup is byte-identical to
the live store before changing anything.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# The SUMMARY voucher entity types — exactly the set whose key gained
# `source_company`. Matches keys.STABLE_FIELDS' own `_VOUCHER_STABLE_FIELDS`
# entries; `*_detail` is excluded on purpose (see the module docstring).
VOUCHER_ENTITY_TYPES: tuple[str, ...] = (
    "sales", "purchase", "receipt", "payment", "journal", "contra",
    "sales_return", "purchase_return",
)

STORE_FILE = REPO_ROOT / "data" / "tally_history" / "tally_historical_store.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_backup(backup_dir: Path) -> str:
    """The backup must exist and be byte-identical to the live store.
    A stale backup is worse than none — it would restore a different
    dataset while looking like a safety net."""
    backup = backup_dir / STORE_FILE.name
    if not backup.exists():
        raise SystemExit(f"No backup at {backup} — copy {STORE_FILE} there first. Refusing to migrate.")
    live_hash, backup_hash = _sha256(STORE_FILE), _sha256(backup)
    if live_hash != backup_hash:
        raise SystemExit(
            f"Backup at {backup} does not match the live store.\n"
            f"  live   {live_hash}\n  backup {backup_hash}\n"
            "Re-copy the live store to the backup directory and retry. Refusing to migrate."
        )
    return live_hash


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Report the plan; write nothing.")
    parser.add_argument("--backup-dir", default=None,
                        help="Directory holding a byte-identical copy of tally_historical_store.json. Required for a real run.")
    args = parser.parse_args(argv)

    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()

    before = {et: store.count(et) for et in VOUCHER_ENTITY_TYPES}
    print("Records per voucher entity type, before:")
    for entity_type, count in before.items():
        print(f"  {entity_type:18s} {count:>6}")
    print(f"  {'TOTAL':18s} {sum(before.values()):>6}")

    if not args.dry_run:
        if not args.backup_dir:
            raise SystemExit("--backup-dir is required for a real run (see this script's docstring).")
        digest = verify_backup(Path(args.backup_dir))
        print(f"\nBackup verified byte-identical (sha256 {digest[:16]}…).")

    report = store.rekey_records(VOUCHER_ENTITY_TYPES, dry_run=args.dry_run)

    print(f"\n{'PLAN (nothing written)' if args.dry_run else 'MIGRATED'}:")
    for entity_type, stats in sorted(report["by_entity_type"].items()):
        print(f"  {entity_type:18s} total={stats['total']:>6} rekeyed={stats['rekeyed']:>6} "
              f"unchanged={stats['unchanged']:>5} collisions={stats['collisions']:>3}")
    print(f"  {'TOTAL':18s} rekeyed={report['rekeyed']} unchanged={report['unchanged']} "
          f"collisions={report['collisions']}")

    if not args.dry_run:
        # Record counts must be IDENTICAL afterwards — a rekey moves
        # records, it never adds or drops one. Anything else means the
        # migration lost or duplicated data and the backup should be
        # restored.
        after = {et: store.count(et) for et in VOUCHER_ENTITY_TYPES}
        print("\nRecords per voucher entity type, after:")
        drift = False
        for entity_type, count in after.items():
            flag = "" if count == before[entity_type] else f"  <-- CHANGED from {before[entity_type]}"
            if flag:
                drift = True
            print(f"  {entity_type:18s} {count:>6}{flag}")
        if drift or report["collisions"]:
            print("\n*** Record counts moved, or a collision was reported. A rekey must preserve")
            print("*** every record. Restore the backup and investigate before going further.")
            return 1
        print("\nRecord counts unchanged — no record was added, dropped or double-counted.")
        print("\nNEXT: rebuild the analytics store, and restart FastAPI so the running")
        print("      service stops computing the OLD key (see the runbook).")

    if report["collisions"]:
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover — one-off CLI
    raise SystemExit(main())
