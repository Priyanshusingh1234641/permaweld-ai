"""Rich, line-level voucher detail ingestion — Complete TallyPrime Data
Extraction phase.

Companion to ingestion.py's run_ingestion() (per-voucher SUMMARY: date/
voucher_no/party/vch_type/amount only — unchanged, still relied on by
purchase_history.py/outstanding_rollup.py/data_quality.py). This module
captures the FULL voucher instead: every ledger line (party + every tax
line), every inventory line (product/qty/unit/rate/amount), narration,
reference number/date, GSTIN, place of supply — via utils.tally_connector.
fetch_voucher_register_detail_live(), the SAME Voucher Register XML
request as the summary fetchers, just parsed richly.

Same architecture as run_ingestion()/run_master_sync(), reused exactly:
fetch -> normalize (normalize_voucher_detail_rows()) -> stable key
(keys.compute_stable_key(), the new *_detail entity types) -> append-only
store (TallyHistoricalStore.append_records() — the SAME store, different
entity_type values, e.g. "sales_detail" alongside the existing "sales").
Never fabricates a successful run: TALLY_UNAVAILABLE with zero records
if Tally is unreachable.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

from agent_core.tally_history.ingestion import _attach_canonical_identity, _log_ingestion_run
from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.normalize import normalize_voucher_detail_rows
from agent_core.tally_history.store import get_tally_historical_store
from agent_core.tally_history.sync_cursor import get_sync_cursor_store

# (entity_type, Tally VOUCHERTYPENAME) — Sales/Purchase plus the two
# return types (Tally's real built-in voucher type names — "Credit
# Note"/"Debit Note", matching utils.tally_connector.fetch_sales_
# returns_live()/fetch_purchase_returns_live()'s own mapping, never a
# separate "Sales Return" type Tally doesn't have).
_DETAIL_ENTITY_TYPES = (
    ("sales_detail", "Sales"),
    ("purchase_detail", "Purchase"),
    ("sales_return_detail", "Credit Note"),
    ("purchase_return_detail", "Debit Note"),
    # Complete TallyPrime Data Extraction phase, Task 4 — same connector
    # function, same parser (_parse_voucher_details() already checks both
    # LEDGERENTRIES.LIST and the legacy ALLLEDGERENTRIES.LIST tag these
    # four types actually use), zero new code needed beyond this mapping.
    ("receipt_detail", "Receipt"),
    ("payment_detail", "Payment"),
    ("journal_detail", "Journal"),
    ("contra_detail", "Contra"),
    # Stock-vs-Tally Reconciliation phase — a real gap found while
    # building the reconciliation engine: this company genuinely uses
    # Stock Journal (confirmed live, 7 vouchers in the current FY) for
    # internal stock transfer/consumption, which moves real inventory
    # without being a Sales/Purchase/Credit/Debit Note — omitting it
    # would leave item-wise inward/outward permanently short by exactly
    # those vouchers' effect. Same connector function, same generic
    # parser, zero new fetch/parse code — only this mapping entry.
    ("stock_journal_detail", "Stock Journal"),
)


def _month_windows(from_date: str, to_date: str) -> list[tuple[str, str]]:
    """Owner decision (2026-11-05) — journal_detail's live fetch was
    confirmed (twice, not transient) to time out at the connector's
    default 120s when scoped to a wide date range with many journal
    vouchers. Splits [from_date, to_date] (YYYYMMDD strings) into
    calendar-month-aligned (chunk_from, chunk_to) windows, inclusive, in
    order — so every live fetch this module makes stays scoped to at
    most one month, trading one large/slow request for several small/
    reliable ones. A range inside a single month still yields exactly
    one window (no behavior change for the common incremental-sync
    case, which is usually well under a month). Returns [] if
    from_date > to_date (nothing to fetch — never raises)."""
    start = datetime.strptime(from_date, "%Y%m%d").date()
    end = datetime.strptime(to_date, "%Y%m%d").date()
    if start > end:
        return []
    windows: list[tuple[str, str]] = []
    cur = start
    while cur <= end:
        next_month_start = (
            cur.replace(year=cur.year + 1, month=1, day=1) if cur.month == 12
            else cur.replace(month=cur.month + 1, day=1)
        )
        month_end = next_month_start - timedelta(days=1)
        chunk_end = min(month_end, end)
        windows.append((cur.strftime("%Y%m%d"), chunk_end.strftime("%Y%m%d")))
        cur = chunk_end + timedelta(days=1)
    return windows


def _ingest_detail_batch(entity_type: str, rows: list[dict[str, Any]], source_company: str) -> dict[str, Any]:
    normalized = normalize_voucher_detail_rows(rows)
    # MASTER TASK v3 — company-targeting fix. Same additive, non-key
    # "source_company" stamp as ingestion.py's own _ingest_batch() — see
    # that function's docstring for the full reasoning.
    for record in normalized:
        record["source_company"] = source_company
    _attach_canonical_identity(entity_type, normalized)
    store = get_tally_historical_store()
    keys = [compute_stable_key(entity_type, r) for r in normalized]
    result = store.append_records(entity_type, normalized, keys, source="tally_detail")
    out = result.to_dict()
    out["records_fetched"] = len(rows)
    return out


def run_detail_ingestion(
    from_date: str | None = None,
    to_date: str | None = None,
    entity_types: tuple[str, ...] | None = None,
    force_full: bool = False,
) -> dict[str, Any]:
    """Runs one line-level-detail ingestion pass across every entity type
    in _DETAIL_ENTITY_TYPES (or, when `entity_types` is given, only those
    — e.g. ("receipt_detail", "payment_detail", "journal_detail",
    "contra_detail")). Returns exact aggregate + per-entity statistics;
    never raises for "Tally not running", never fabricates records for a
    type whose fetch fails.

    MASTER TASK v3, Part 2 — this function previously had no caller
    anywhere in the app (no router, no scheduler): every one of its own
    detail entity types, including `sales_detail` — the line-item,
    product-level data Part 3's "Omega Magna year-wise" style questions
    actually need — has never been kept current by any real process; any
    existing records came from a one-off manual invocation. Now wired into
    run_scheduled_ingestion() below, which both this module and
    ingestion.py's run_ingestion() share. `from_date` now defaults to None
    (was a required positional arg) for the same incremental-sync-cursor
    reason run_ingestion()'s own signature changed — see that function's
    docstring and agent_core.tally_history.sync_cursor's module header for
    the full reasoning. An explicit `from_date` still overrides every
    selected entity exactly as before."""
    import utils.tally_connector as tally_connector
    from utils.tally_connector import get_company_name, is_tally_running
    from utils.tally_company import CompanyMismatchError, verify_target_company

    started_at = datetime.now(timezone.utc).isoformat()

    if not is_tally_running():
        # Same deliberate "not logged to the activity log" choice as
        # ingestion.py's run_ingestion() — see that function's own
        # comment at this exact point for the reasoning.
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

    # MASTER TASK v3 — company-targeting fix. Same guard, same reasoning,
    # as ingestion.py's own run_ingestion() — see that function's comment
    # at this exact point.
    try:
        source_company = verify_target_company(get_company_name)
    except CompanyMismatchError as e:
        completed_at = datetime.now(timezone.utc).isoformat()
        result_payload = {
            "status": "COMPANY_MISMATCH",
            "started_at": started_at,
            "completed_at": completed_at,
            "records_fetched": 0,
            "records_added": 0,
            "duplicates_skipped": 0,
            "errors": [str(e)],
            "by_entity": [],
            "configured_company": e.configured,
            "actual_company": e.actual,
        }
        _log_ingestion_run("TallyDetailIngestion", result_payload)
        return result_payload

    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")

    selected_entity_types = _DETAIL_ENTITY_TYPES
    if entity_types is not None:
        wanted = set(entity_types)
        selected_entity_types = tuple(e for e in _DETAIL_ENTITY_TYPES if e[0] in wanted)

    by_entity: list[dict[str, Any]] = []
    errors: list[str] = []
    cursor_store = get_sync_cursor_store()

    for entity_type, voucher_type_name in selected_entity_types:
        entity_from_date = from_date if from_date is not None else cursor_store.next_from_date(entity_type, force_full)
        t0 = time.monotonic()
        try:
            rows: list[dict[str, Any]] = []
            for chunk_from, chunk_to in _month_windows(entity_from_date, to_date):
                rows.extend(tally_connector.fetch_voucher_register_detail_live(voucher_type_name, chunk_from, chunk_to))
            result = _ingest_detail_batch(entity_type, rows, source_company)
            duration = time.monotonic() - t0
            cursor_store.record_attempt(
                entity_type, status="success", to_date=to_date, duration_seconds=duration,
                records_fetched=result["records_fetched"], records_added=result["records_added"],
            )
            result["from_date_used"] = entity_from_date
            result["duration_seconds"] = round(duration, 2)
            by_entity.append(result)
        except Exception as e:  # noqa: BLE001 — one entity's failure must not abort the others
            duration = time.monotonic() - t0
            cursor_store.record_attempt(entity_type, status="error", to_date=None, duration_seconds=duration, error=str(e))
            errors.append(f"{entity_type}: {type(e).__name__}: {e}")

    completed_at = datetime.now(timezone.utc).isoformat()
    total_fetched = sum(e.get("records_fetched", 0) for e in by_entity)
    total_added = sum(e["records_added"] for e in by_entity)
    total_dupes = sum(e["duplicates_skipped"] for e in by_entity)

    result_payload = {
        "status": "OK" if not errors else "PARTIAL_ERROR",
        "started_at": started_at,
        "completed_at": completed_at,
        "records_fetched": total_fetched,
        "records_added": total_added,
        "duplicates_skipped": total_dupes,
        "errors": errors,
        "by_entity": by_entity,
        "source_company": source_company,
    }
    _log_ingestion_run("TallyDetailIngestion", result_payload)
    return result_payload


def run_scheduled_ingestion(force_full: bool = False) -> dict[str, Any]:
    """MASTER TASK v3, Part 2 — the single real entry point the daily
    scheduler (server/src/services/tallyIngestionScheduler.ts) now calls,
    combining run_ingestion() (summary-level sales/purchase/stock/
    outstanding/vouchers) and run_detail_ingestion() (line-item detail,
    including `sales_detail` for the first time ever on an ongoing,
    automated basis) into one logical run — reusing both unchanged, never
    duplicating their fetch/normalize/ingest logic. If Tally is
    unavailable, both legs report TALLY_UNAVAILABLE honestly (unchanged
    behavior) rather than one masking the other's real status."""
    from agent_core.tally_history.ingestion import run_ingestion

    summary_result = run_ingestion(force_full=force_full)
    detail_result = run_detail_ingestion(force_full=force_full)

    combined_errors = list(summary_result.get("errors", [])) + list(detail_result.get("errors", []))
    statuses = {summary_result["status"], detail_result["status"]}
    # MASTER TASK v3 — company-targeting fix. Checked before
    # TALLY_UNAVAILABLE: both legs call verify_target_company()
    # independently and will agree (the same, deterministic check), so
    # "wrong company open" must never be masked as a generic partial
    # error or confused with Tally being offline.
    if "COMPANY_MISMATCH" in statuses:
        overall_status = "COMPANY_MISMATCH"
    elif statuses == {"TALLY_UNAVAILABLE"}:
        overall_status = "TALLY_UNAVAILABLE"
    elif combined_errors:
        overall_status = "PARTIAL_ERROR"
    else:
        overall_status = "OK"

    return {
        "status": overall_status,
        "started_at": summary_result["started_at"],
        "completed_at": detail_result["completed_at"],
        "records_fetched": summary_result["records_fetched"] + detail_result["records_fetched"],
        "records_added": summary_result["records_added"] + detail_result["records_added"],
        "duplicates_skipped": summary_result["duplicates_skipped"] + detail_result["duplicates_skipped"],
        "errors": combined_errors,
        # MASTER TASK v3 — company-targeting fix. Found via live
        # end-to-end verification (not caught by any mocked unit test):
        # the scheduler (tallyIngestionScheduler.ts) reads these two
        # fields straight off this function's own HTTP response — same
        # fields the manual from_date branch in fastapi_service/routers/
        # tally_connect.py already returns.
        "configured_company": summary_result.get("configured_company") or detail_result.get("configured_company"),
        "actual_company": summary_result.get("actual_company") or detail_result.get("actual_company"),
        "summary": summary_result,
        "detail": detail_result,
    }
