"""Re-normalize the customer identity store and backfill voucher ids.

Customer-identity mapping fix, 2026-12-13. Run once after
agent_core/customer_history/keys.py's normalize_customer_name() was
strengthened (see the long comment there for the measurements and for
exactly which spellings it now folds together).

WHY A MIGRATION IS NEEDED AT ALL. Every canonical record stores the
normalized form of its own name, and the matcher compares against that
stored value. Strengthening the normalizer therefore does nothing on its
own: the stored keys are still the OLD normalization, so
"BHARAT PETROLEUM CORPORATION LTD." would keep missing its twin. The
stored keys have to be recomputed, and the vouchers re-resolved against
them.

WHAT IT DOES, in order:

  1. RE-NORMALIZE every canonical record's normalized_customer_name and
     its aliases. Canonical IDs are NOT recomputed — they are opaque,
     already referenced by thousands of stored voucher records, and
     changing them would orphan every one of those references. Only the
     matching KEY changes.

  2. MERGE records that now share a key. Two records whose names
     normalize identically are the same customer by the system's own
     tier-1 definition — "APOLLO TYRES LIMITED" and "APOLLO TYRES LTD.",
     "L & T" and "L&T". This is NOT the fuzzy auto-merge the project has
     always refused: it is exact key equality after orthographic
     normalization, which is the same rule tier 1 already applies.
     Measured before running: 28 such groups covering 56 records, every
     one visibly the same company.

     The survivor is deterministic (earliest first_seen, then lowest id,
     so a re-run picks the same one). The absorbed record is KEPT, not
     deleted — marked `merged_into` so it stops participating in
     matching and listing, while any stored reference to its id still
     resolves. Its name becomes an alias on the survivor, and both
     records get an audit entry.

  3. BACKFILL every voucher record's canonical_customer_id by
     re-resolving its party through the real identity service. Bank/cash
     ledgers stay excluded exactly as ingestion excludes them — a bank
     is not a customer and must never acquire an identity.

SAFETY. Read `--dry-run` output before running for real; it reports
everything it would change and writes nothing. The real run requires
`--apply`. Back up data/customer_identity/ first (the repo's
backups/ directory already holds one taken for this change).
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from agent_core.customer_history.keys import normalize_customer_name
from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store

# Voucher entity types that carry a `party` and therefore an identity.
# Kept in step with agent_core/tally_history/ingestion.py's own tagging
# scope: every entity type _attach_canonical_identity() tags must appear
# here, or the backfill silently leaves that type on its pre-fix ids.
# `purchase_return` and `contra` were missing on the 2026-12-13 run and
# were added 2026-12-14 after one real party (ADITYA INTERNATIONAL CO.,
# a live supplier already carrying cust_8bf989f65e12a562 on its 12
# `purchase` vouchers) was found still NULL on its single debit note.
# "stock" has no customer field at all and is deliberately absent, the
# same exclusion ingestion makes.
VOUCHER_ENTITY_TYPES = (
    "sales", "sales_detail", "purchase", "purchase_detail",
    "receipt", "payment", "journal", "outstanding", "sales_return",
    "purchase_return", "contra",
)

SOURCE_SYSTEM = "tally_history"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Step 1 + 2 — the identity store
# ---------------------------------------------------------------------------
def _survivor_sort_key(record: CanonicalCustomerRecord) -> tuple[str, str]:
    """Deterministic survivor choice: earliest first_seen wins, with the
    canonical id as a tie-break so two records created in the same
    instant still order stably. Re-running the migration therefore picks
    the same survivor every time."""
    return (record.first_seen or "", record.canonical_customer_id)


def renormalize_and_merge(store: CustomerIdentityStore, apply: bool) -> dict[str, Any]:
    records = [r for r in store.list_all_canonical() if not getattr(r, "merged_into", None)]
    by_key: dict[str, list[CanonicalCustomerRecord]] = defaultdict(list)
    renormalized = 0

    for record in records:
        new_key = normalize_customer_name(record.display_name)
        if not new_key:
            # A record whose display name normalizes to nothing (blank or
            # punctuation-only) is left exactly as it is — there is no
            # safe key to give it, and inventing one is the thing this
            # whole module refuses to do.
            continue
        if new_key != record.normalized_customer_name:
            renormalized += 1
        by_key[new_key].append(record)

    merges: list[dict[str, Any]] = []
    for key, group in sorted(by_key.items()):
        if len(group) < 2:
            continue
        ordered = sorted(group, key=_survivor_sort_key)
        survivor, absorbed = ordered[0], ordered[1:]
        merges.append({
            "key": key,
            "survivor": (survivor.canonical_customer_id, survivor.display_name),
            "absorbed": [(r.canonical_customer_id, r.display_name) for r in absorbed],
        })

    if not apply:
        return {"renormalized": renormalized, "merges": merges, "applied": False}

    now = _now()
    for key, group in sorted(by_key.items()):
        ordered = sorted(group, key=_survivor_sort_key)
        survivor, absorbed = ordered[0], ordered[1:]

        survivor.normalized_customer_name = key
        survivor.aliases = sorted({normalize_customer_name(a) or a for a in survivor.aliases} - {key})

        for other in absorbed:
            # The absorbed record's own name and aliases become the
            # survivor's aliases, so a later lookup by either spelling
            # still finds the surviving customer.
            for alias in {other.normalized_customer_name, *other.aliases}:
                alias_key = normalize_customer_name(alias) or alias
                if alias_key and alias_key != key and alias_key not in survivor.aliases:
                    survivor.aliases.append(alias_key)
            for ref in other.source_records:
                if not any(s.source_system == ref.source_system and s.source_customer_name == ref.source_customer_name
                           for s in survivor.source_records):
                    survivor.source_records.append(ref)
            survivor.history.append({
                "event": "absorbed_duplicate_identity", "timestamp": now,
                "absorbed_canonical_id": other.canonical_customer_id,
                "absorbed_display_name": other.display_name,
                "reason": "identical normalized name after the 2026-12-13 orthographic normalization fix",
            })

            other.merged_into = survivor.canonical_customer_id
            other.history.append({
                "event": "merged_into", "timestamp": now,
                "survivor_canonical_id": survivor.canonical_customer_id,
                "reason": "identical normalized name after the 2026-12-13 orthographic normalization fix",
            })
            store.save_canonical(other)

        store.save_canonical(survivor)

    # Records that did not collide still need their key rewritten.
    for key, group in by_key.items():
        if len(group) == 1:
            only = group[0]
            if only.normalized_customer_name != key:
                only.normalized_customer_name = key
                only.aliases = sorted({normalize_customer_name(a) or a for a in only.aliases} - {key})
                only.history.append({"event": "normalized_name_recomputed", "timestamp": now, "new_key": key})
                store.save_canonical(only)

    return {"renormalized": renormalized, "merges": merges, "applied": True}


# ---------------------------------------------------------------------------
# Step 3 — backfill the voucher records
# ---------------------------------------------------------------------------
def backfill_vouchers(apply: bool) -> dict[str, Any]:
    from agent_core.customer_identity.service import resolve_or_create_canonical_customer
    from agent_core.tally_history.non_customer_ledgers import load_non_customer_ledger_names_from_store
    from agent_core.tally_history.store import get_tally_historical_store

    excluded = load_non_customer_ledger_names_from_store()
    store = get_tally_historical_store()
    # One resolution per distinct party name, not per voucher — the
    # service is idempotent but it writes to the identity store on every
    # call, and there are thousands of vouchers over a few hundred names.
    resolved: dict[str, str | None] = {}
    stats = {"examined": 0, "changed": 0, "still_none": 0, "excluded_ledger": 0, "by_entity": defaultdict(int)}

    assignments: dict[str, str | None] = {}

    for entity_type in VOUCHER_ENTITY_TYPES:
        records = store.list_all(entity_type)
        for rec in records:
            data = rec.get("data") or {}
            party = data.get("party")
            stats["examined"] += 1
            if not party:
                continue
            if party in excluded:
                # A bank/cash ledger is the "party" on a transfer, not a
                # customer. It must stay without an identity — the same
                # exclusion ingestion applies, re-applied here so the
                # migration can never hand one an identity by accident.
                stats["excluded_ledger"] += 1
                continue
            if party not in resolved:
                if apply:
                    result = resolve_or_create_canonical_customer(party, SOURCE_SYSTEM)
                    resolved[party] = result.get("canonical_customer_id")
                else:
                    from agent_core.customer_identity.matcher import EXACT, match_customer

                    m = match_customer(party, get_customer_identity_store())
                    resolved[party] = m.canonical_customer_id if m.status == EXACT else "<would-create>"
            new_id = resolved[party]
            if new_id is None:
                stats["still_none"] += 1
            if data.get("canonical_customer_id") != new_id:
                stats["changed"] += 1
                stats["by_entity"][entity_type] += 1
                if apply:
                    assignments[rec["stable_record_key"]] = new_id

    if apply and assignments:
        # One locked write for the whole backfill, through the store's
        # own narrow setter — never by mutating the dicts list_all()
        # returned, which would bypass the file lock this store uses to
        # stay safe against a concurrent ingestion run.
        stats["written"] = store.set_canonical_customer_ids(assignments)

    stats["by_entity"] = dict(stats["by_entity"])
    stats["distinct_parties"] = len(resolved)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="actually write; without it, nothing is changed")
    args = parser.parse_args()
    apply = args.apply

    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{'APPLYING' if apply else 'DRY RUN — nothing will be written'}\n")

    store = get_customer_identity_store()
    result = renormalize_and_merge(store, apply)
    print(f"STEP 1/2 — identity store")
    print(f"   records whose normalized key changes: {result['renormalized']}")
    print(f"   duplicate groups to merge:            {len(result['merges'])}")
    for m in result["merges"]:
        print(f"      [{m['key']}]  survivor {m['survivor'][0]} {m['survivor'][1]!r}")
        for cid, name in m["absorbed"]:
            print(f"          absorbs {cid} {name!r}")

    print(f"\nSTEP 3 — voucher backfill")
    stats = backfill_vouchers(apply)
    print(f"   voucher records examined: {stats['examined']}")
    print(f"   distinct party names:     {stats['distinct_parties']}")
    print(f"   records whose id changes: {stats['changed']}")
    print(f"   per entity:               {stats['by_entity']}")
    print(f"   bank/cash ledger rows kept without an identity: {stats['excluded_ledger']}")
    print(f"   still without an identity: {stats['still_none']}")
    if not apply:
        print("\nRe-run with --apply to write these changes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
