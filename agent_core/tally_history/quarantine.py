"""Quarantine — MASTER TASK v3.

Moves (never deletes) records out of the main historical store when
their source company turns out to be unverifiable — the real incident
this exists for: a 2026-11-03 ingestion run (316 sales + 52 purchase +
12 stock + 2 sales_return records) that predates this app's company-
targeting guard entirely, whose source company was never recorded
anywhere and can no longer be determined. 316 of those sales records
and part of the purchase batch carry FY2026-27 dates that don't exist
in the confirmed company ("Permaweld Private Limited (from 1-Apr-24)",
whose real last voucher is 2025-07-23) — so the whole run's provenance
is unknown, not just the out-of-range rows within it.

Quarantined records are written verbatim (nothing altered) to
data/tally_quarantine/<file>.json with a `reason` note, then removed
from the main store via TallyHistoricalStore.remove_records(). Removal
from the main store is also the ENTIRE exclusion mechanism — the
analytics store, every report, and JARVIS all read from the main store,
so a quarantined record simply isn't there to be read. No separate
exclusion list needs to exist anywhere else.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_core.tally_history.store import get_tally_historical_store

QUARANTINE_DIR = Path(__file__).resolve().parents[2] / "data" / "tally_quarantine"


def quarantine_records_by_ingested_at_prefix(
    ingested_at_prefix: str, reason: str, quarantine_filename: str
) -> dict[str, Any]:
    """Finds every record in the main store whose `ingested_at` starts
    with `ingested_at_prefix` (e.g. "2026-11-03"), writes them verbatim
    (plus `reason`) to data/tally_quarantine/<quarantine_filename>, then
    removes them from the main store. Refuses to overwrite an existing
    quarantine file at that path (each quarantine event gets its own
    file, same no-clobber discipline as capture_raw_response_for_
    diagnostics() in utils/tally_connector.py). No-op (nothing written,
    nothing removed) if no record matches the prefix."""
    store = get_tally_historical_store()
    all_records = store.list_all()
    matching = [r for r in all_records if r.get("ingested_at", "").startswith(ingested_at_prefix)]

    if not matching:
        return {"quarantined": 0, "by_entity_type": {}, "quarantine_file": None}

    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    quarantine_path = QUARANTINE_DIR / quarantine_filename
    if quarantine_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing quarantine file: {quarantine_path}")

    payload = {
        "reason": reason,
        "quarantined_at": datetime.now(timezone.utc).isoformat(),
        "source_ingested_at_prefix": ingested_at_prefix,
        "record_count": len(matching),
        "records": matching,
    }
    with open(quarantine_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    keys = [r["stable_record_key"] for r in matching]
    removed = store.remove_records(keys)

    by_entity_type = dict(Counter(r["entity_type"] for r in matching))
    return {"quarantined": removed, "by_entity_type": by_entity_type, "quarantine_file": str(quarantine_path)}


# Entity types with no real date/voucher_no/vch_type of their own (e.g.
# "stock" — a point-in-time snapshot keyed by product name/as_on_date)
# — _voucher_natural_key() below returns None for these; they are
# resolved by same-batch inference instead (see
# resolve_quarantine_against_known_companies()).
_KEYLESS_ENTITY_TYPES = frozenset({"stock", "stock_item_current", "ledger_outstanding"})


def _voucher_natural_key(data: dict[str, Any]) -> tuple | None:
    if "voucher_no" not in data and "date" not in data:
        return None
    return (data.get("date"), data.get("voucher_no"), data.get("vch_type"))


def resolve_quarantine_against_known_companies(quarantine_path: str | Path, store: Any = None) -> dict[str, Any]:
    """MASTER TASK v3, multi-company fix, step 4. Compares each
    quarantined record against the companies now confirmed in the main
    store (TALLY_COMPANIES), by the same loose natural-voucher-identity
    match company_merge.py's resolve_voucher_overlap() uses (date +
    voucher_no + vch_type — deliberately not the full stable key). A
    "confirmed" record is NOT re-inserted into the main store — the
    match itself proves an equivalent, properly-sourced record is
    already there (from that company's own real ingestion); re-
    inserting the quarantined copy would just recreate the double-
    counting problem resolve_voucher_overlap() exists to prevent. It is
    simply removed from the active quarantine file (no longer "unknown
    provenance" — fully explained) and recorded in the returned report,
    which is the "restore" this step performs: provenance is restored,
    not a redundant copy of data already present.

    A keyless entity type (see _KEYLESS_ENTITY_TYPES — e.g. "stock", a
    snapshot with no voucher identity at all) cannot be matched this
    way; it is attributed to whichever company the SAME quarantine
    batch's voucher-shaped records matched, by majority (same source
    system, same ingestion moment) — reported separately as "inferred",
    never conflated with a real match.

    Any record that genuinely matches no configured company stays
    quarantined, unchanged, in a rewritten version of the same file."""
    from utils.tally_company import get_target_companies

    if store is None:
        store = get_tally_historical_store()
    quarantine_path = Path(quarantine_path)
    with open(quarantine_path, encoding="utf-8") as f:
        payload = json.load(f)

    configured_companies = [c["name"] for c in get_target_companies()]

    # One natural-key index per configured company, built once, reused
    # for every quarantined record's lookup.
    company_keys: dict[str, set[tuple]] = {name: set() for name in configured_companies}
    for record in store.list_all():
        key = _voucher_natural_key(record.get("data") or {})
        if key is None:
            continue
        company = (record.get("data") or {}).get("source_company")
        if company in company_keys:
            company_keys[company].add(key)

    confirmed: list[dict[str, Any]] = []
    keyless: list[dict[str, Any]] = []
    still_unmatched: list[dict[str, Any]] = []

    for record in payload["records"]:
        key = _voucher_natural_key(record.get("data") or {})
        if key is None:
            keyless.append(record)
            continue
        matched_company = next((name for name, keys in company_keys.items() if key in keys), None)
        if matched_company:
            confirmed.append({**record, "_resolved_company": matched_company})
        else:
            still_unmatched.append(record)

    # Keyless records (e.g. stock) inferred from the SAME batch's own
    # confirmed majority — never guessed independently of real evidence
    # in this same quarantine file.
    majority_company = None
    if confirmed:
        majority_company = Counter(r["_resolved_company"] for r in confirmed).most_common(1)[0][0]
    inferred: list[dict[str, Any]] = []
    for record in keyless:
        if majority_company:
            inferred.append({**record, "_resolved_company": majority_company, "_resolution": "inferred_same_batch"})
        else:
            still_unmatched.append(record)

    payload["records"] = still_unmatched
    payload["record_count"] = len(still_unmatched)
    with open(quarantine_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    return {
        "quarantine_file": str(quarantine_path),
        "total_reviewed": len(confirmed) + len(inferred) + len(still_unmatched),
        "confirmed_matches": dict(Counter(r["_resolved_company"] for r in confirmed)),
        "confirmed_count": len(confirmed),
        "inferred_matches": dict(Counter(r["_resolved_company"] for r in inferred)),
        "inferred_count": len(inferred),
        "still_quarantined_count": len(still_unmatched),
        "still_quarantined": still_unmatched,
    }
