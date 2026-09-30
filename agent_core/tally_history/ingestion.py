"""Automated Tally Ingestion Orchestration — Phase 27.

Fetches REAL data from the existing live Tally connector
(utils.tally_connector), normalizes it, computes a deterministic stable key
per record (agent_core.tally_history.keys), and appends only genuinely new
records to the isolated TallyHistoricalStore. Never fabricates a successful
run: if Tally's HTTP server is not reachable, this returns a clearly
labeled TALLY_UNAVAILABLE result with zero fetched/added records rather
than pretending data was ingested.

Scope boundary (Phase 27 stops here): does NOT touch any existing
authoritative business file (desk Excel workbooks, permaweld.db). Does NOT
create or update any learning-evidence/recommendation/outcome record, and
does NOT call training_readiness — the historical store built here is a
new, separate input that a LATER phase may choose to connect to that
pipeline. This module only ever performs: fetch (read-only) -> normalize
-> resolve canonical identity -> append to its own isolated store.

Phase 28 addition: every record with a `party` field (sales, purchase,
outstanding) is additionally tagged with a `canonical_customer_id` by
calling agent_core.customer_identity.service.resolve_or_create_canonical_
customer() — the SAME identity layer every other source uses, so a party
seen via Tally and the identically-spelled client seen via desk Excel
resolve to the same canonical customer. This is purely additive metadata:
it is never included in compute_stable_key()'s hash (see
agent_core/tally_history/keys.py's STABLE_FIELDS), so it cannot change
Phase 27's dedup/append-only guarantees. Never merges two existing
canonical customers — an uncertain party name becomes a REVIEW_REQUIRED
entry (canonical_customer_id stays None on that record until a human
resolves it), never a silent guess.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.normalize import (
    normalize_outstanding_rows,
    normalize_stock_rows,
    normalize_voucher_rows,
)
from agent_core.tally_history.store import get_tally_historical_store

TALLY_HISTORY_SOURCE_SYSTEM = "tally_history"

# Tally AI Agent phase, Part 3 — a sensible, documented default historical
# period (Tally has no "list all data since inception" report; SOME from
# date is always required). 12 months, not hardcoded to one fixed calendar
# year — computed relative to "today" each time this is called, so
# "fetch the last one year" always means the last 12 months from now, not
# a stale constant.
DEFAULT_HISTORICAL_MONTHS = 12


def default_historical_from_date(months: int = DEFAULT_HISTORICAL_MONTHS) -> str:
    """YYYYMMDD, `months` calendar months before today (approximated as
    months*30 days — Tally's date filter only needs a real, sane boundary,
    not calendar-exact month arithmetic)."""
    return (datetime.now() - timedelta(days=months * 30)).strftime("%Y%m%d")


# Voucher-shaped entity types — all normalized via normalize_voucher_rows()
# and keyed via the same _VOUCHER_STABLE_FIELDS (see keys.py). Each maps to
# (fetch_function_name, result vch_type label already set by that fetcher).
_VOUCHER_ENTITY_FETCHERS = (
    ("receipt", "fetch_receipts_live"),
    ("payment", "fetch_payments_live"),
    ("journal", "fetch_journal_live"),
    ("contra", "fetch_contra_live"),
    ("sales_return", "fetch_sales_returns_live"),
    ("purchase_return", "fetch_purchase_returns_live"),
)


def _attach_canonical_identity(entity_type: str, normalized: list[dict[str, Any]]) -> None:
    """In place: adds canonical_customer_id (or None) to each record with a
    `party` field. Stock records have no customer field and are untouched."""
    if entity_type == "stock":
        return
    from agent_core.customer_identity.service import resolve_or_create_canonical_customer

    for record in normalized:
        party = record.get("party")
        if not party:
            record["canonical_customer_id"] = None
            continue
        result = resolve_or_create_canonical_customer(party, TALLY_HISTORY_SOURCE_SYSTEM)
        record["canonical_customer_id"] = result.get("canonical_customer_id")  # None when MATCH_REVIEW_REQUIRED/UNMATCHED


def _ingest_batch(entity_type: str, normalized: list[dict[str, Any]]) -> dict[str, Any]:
    _attach_canonical_identity(entity_type, normalized)
    store = get_tally_historical_store()
    keys = [compute_stable_key(entity_type, r) for r in normalized]
    result = store.append_records(entity_type, normalized, keys)
    return result.to_dict()


def run_ingestion(from_date: str = "20220401", to_date: str | None = None) -> dict[str, Any]:
    """Runs one full ingestion pass across sales, purchases, stock, and
    outstanding, using ONLY the existing live connector
    (utils.tally_connector — no Excel-export path is touched by this
    phase). Returns exact aggregate + per-entity statistics; never raises
    for a normal "Tally not running" condition, and never fabricates
    records for any entity whose fetch fails."""
    import utils.tally_connector as tally_connector
    from utils.tally_connector import (
        fetch_outstanding_live,
        fetch_purchases_live,
        fetch_sales_live,
        fetch_stock_live,
        is_tally_running,
    )

    started_at = datetime.now(timezone.utc).isoformat()

    if not is_tally_running():
        return {
            "status": "TALLY_UNAVAILABLE",
            "started_at": started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "records_fetched": 0,
            "records_added": 0,
            "duplicates_skipped": 0,
            "errors": ["Tally HTTP server is not reachable — no data was fetched, nothing was fabricated."],
            "by_entity": [],
        }

    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")

    by_entity: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        sales_df = fetch_sales_live(from_date, to_date)
        by_entity.append(_ingest_batch("sales", normalize_voucher_rows(sales_df, "Sales")))
    except Exception as e:  # noqa: BLE001 — one entity's failure must not abort the others
        errors.append(f"sales: {e}")

    try:
        purchase_df = fetch_purchases_live(from_date, to_date)
        by_entity.append(_ingest_batch("purchase", normalize_voucher_rows(purchase_df, "Purchase")))
    except Exception as e:  # noqa: BLE001
        errors.append(f"purchase: {e}")

    try:
        stock_df = fetch_stock_live(to_date)
        by_entity.append(_ingest_batch("stock", normalize_stock_rows(stock_df, to_date)))
    except Exception as e:  # noqa: BLE001
        errors.append(f"stock: {e}")

    try:
        outstanding_df = fetch_outstanding_live(to_date)
        by_entity.append(_ingest_batch("outstanding", normalize_outstanding_rows(outstanding_df)))
    except Exception as e:  # noqa: BLE001
        errors.append(f"outstanding: {e}")

    # Tally AI Agent phase — receipts/payments/journal/contra/returns, all
    # voucher-shaped (same normalize_voucher_rows() as sales/purchase
    # above), each independently try/excepted so one entity's failure can
    # never abort the others, exactly matching the pattern above.
    for entity_type, fetch_fn_name in _VOUCHER_ENTITY_FETCHERS:
        try:
            fetch_fn = getattr(tally_connector, fetch_fn_name)
            df = fetch_fn(from_date, to_date)
            by_entity.append(_ingest_batch(entity_type, normalize_voucher_rows(df, entity_type)))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{entity_type}: {e}")

    completed_at = datetime.now(timezone.utc).isoformat()
    total_fetched = sum(e["records_fetched"] for e in by_entity)
    total_added = sum(e["records_added"] for e in by_entity)
    total_dupes = sum(e["duplicates_skipped"] for e in by_entity)

    return {
        "status": "OK" if not errors else "PARTIAL_ERROR",
        "started_at": started_at,
        "completed_at": completed_at,
        "records_fetched": total_fetched,
        "records_added": total_added,
        "duplicates_skipped": total_dupes,
        "errors": errors,
        "by_entity": by_entity,
    }
