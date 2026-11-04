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
