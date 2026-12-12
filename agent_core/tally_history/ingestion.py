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

import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.normalize import (
    normalize_outstanding_rows,
    normalize_stock_rows,
    normalize_voucher_rows,
)
from agent_core.tally_history.store import get_tally_historical_store
from agent_core.tally_history.sync_cursor import get_sync_cursor_store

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


def _attach_canonical_identity(
    entity_type: str,
    normalized: list[dict[str, Any]],
    non_customer_ledger_names: set[str] | None = None,
) -> None:
    """In place: adds canonical_customer_id (or None) to each record with a
    `party` field. Stock records have no customer field and are untouched.

    `non_customer_ledger_names` (Task 3, Complete TallyPrime Data
    Extraction phase): real bank/cash ledger names (see agent_core.
    tally_history.non_customer_ledgers) that must NEVER be resolved into
    a canonical customer — a bank/cash ledger is the "party" on a bank
    transfer or cash payment, not a real customer, and creating a
    canonical customer record for "Demo Customer 52" pollutes the shared
    customer_identity_store.json. Defaults to the real, live set loaded
    from the already-extracted ledger_master data when not explicitly
    passed, so every existing caller (and every existing test that does
    not pass this argument) keeps working — an empty/unavailable
    ledger_master degrades to "nothing excluded", never an error."""
    if entity_type == "stock":
        return
    from agent_core.customer_identity.service import resolve_or_create_canonical_customer

    if non_customer_ledger_names is None:
        from agent_core.tally_history.non_customer_ledgers import load_non_customer_ledger_names_from_store

        non_customer_ledger_names = load_non_customer_ledger_names_from_store()

    for record in normalized:
        party = record.get("party")
        if not party:
            record["canonical_customer_id"] = None
            continue
        if party in non_customer_ledger_names:
            record["canonical_customer_id"] = None
            record["identity_excluded_reason"] = (
                "Bank/cash ledger (real Tally group) — never resolved to a canonical customer identity."
            )
            continue
        result = resolve_or_create_canonical_customer(party, TALLY_HISTORY_SOURCE_SYSTEM)
        record["canonical_customer_id"] = result.get("canonical_customer_id")  # None when MATCH_REVIEW_REQUIRED/UNMATCHED


def _ingest_batch(entity_type: str, normalized: list[dict[str, Any]], source_company: str) -> dict[str, Any]:
    """MASTER TASK v3 — company-targeting fix. `source_company` (the
    REAL company name verify_target_company() just confirmed Tally
    answered from, not merely the configured one) is stamped onto every
    record — and it is stamped BEFORE compute_stable_key() runs below,
    which now matters: for the entity types whose key includes it,
    computing the key first would produce a key that can never match
    the stored one.

    Which types those are has grown twice, both times for the same real
    bug — a record carried forward across a company split hashes
    IDENTICALLY under either company, so a later re-confirmation under
    the NEW current company is skipped as an already-seen duplicate and
    the record can never be re-tagged:

      * "outstanding"/"payable" — Phase B, Tally Full Accuracy,
        2026-12-05. 24 of 84 real open bills were stuck tagged to the
        old company, undercounting current-company outstanding by ~29%.
      * every SUMMARY VOUCHER type — 2026-12-12. Tally returned 436
        FY2026-27 sales vouchers while only 132 stored records carried
        the current company. See keys.py's own note on
        _VOUCHER_STABLE_FIELDS for the two consequences this had
        (reconciliation blind to other-company records, and the
        Rs 42,480 FY sales gap).

    The `*_detail` types still exclude it deliberately — derived records
    reference them by `source_stable_key`. For master types the key is
    the name alone, so there the stamp is pure metadata.

    SNAPSHOT MANIFEST, 2026-12-06. For a snapshot entity (Bills
    Receivable/Payable, stock, ledger balances) this now also records
    WHICH keys this fetch returned — see agent_core/tally_history/
    snapshot_manifest.py for why an append-only, deduplicating store
    cannot answer "what is pending right now" without it. Recorded AFTER
    append_records() succeeds, so a manifest can never name a key that
    is not in the store; a manifest failure is swallowed, because losing
    the "what did this run see" metadata must never fail the real
    ingestion that already succeeded."""
    for record in normalized:
        record["source_company"] = source_company
    _attach_canonical_identity(entity_type, normalized)
    store = get_tally_historical_store()
    keys = [compute_stable_key(entity_type, r) for r in normalized]
    result = store.append_records(entity_type, normalized, keys)
    _record_snapshot_manifest(entity_type, source_company, keys, store_dir=getattr(store, "_store_dir", None))
    return result.to_dict()


def _record_snapshot_manifest(entity_type: str, source_company: str, keys: list[str], store_dir=None) -> None:
    """`store_dir` is the directory of the historical store these records
    just went into, so the manifest lands beside them — see
    get_snapshot_manifest_store()'s own docstring for the test-isolation
    bug that makes this necessary rather than cosmetic."""
    from agent_core.tally_history.snapshot_manifest import (
        SNAPSHOT_ENTITY_TYPES,
        get_snapshot_manifest_store,
    )

    if entity_type not in SNAPSHOT_ENTITY_TYPES:
        return
    try:
        get_snapshot_manifest_store(store_dir).record(entity_type, source_company, keys)
    except Exception:  # noqa: BLE001 — metadata only; never fail a successful ingestion over it
        pass


def _run_dated_entity(
    entity_type: str,
    fetch_and_normalize: Callable[[str, str], list[dict[str, Any]]],
    to_date: str,
    from_date_override: str | None,
    force_full: bool,
    by_entity: list[dict[str, Any]],
    errors: list[str],
    source_company: str,
) -> None:
    """One entity's full fetch -> normalize -> ingest -> cursor-record
    cycle, uniform across every date-ranged entity type (sales, purchase,
    and every voucher-shaped type) — this is what replaced Part 2's own
    found reliability bug (see this module's header): every attempt,
    success OR failure, is now timed and recorded in the sync cursor, so a
    silent failure is no longer possible (it previously vanished into an
    in-memory `errors` list nothing persisted). `fetch_and_normalize`
    receives (from_date, to_date) and must return the already-normalized
    record list (never a raw DataFrame) so this helper stays entity-shape
    agnostic.

    Fix (Tally sales-register slowness, 2026-11-12, SYSTEM_TEST_REPORT.md
    F3/Fix 5) — `fetch_and_normalize` is now called once per calendar-
    month window (agent_core.tally_history.voucher_detail_ingestion.
    _month_windows(), the same chunking journal_detail/sales_detail/etc.
    already use for line-item detail — imported lazily here specifically
    to avoid a module-level import cycle, since that module already
    imports from this one) instead of once for the entire [from_date,
    to_date] range in a single Tally request. Confirmed live: a single
    ~4-year sales-register fetch took 83s; purchase, over the identical
    range, took 3.4s — this hits every date-ranged entity through this
    one shared helper (sales, purchase, and every _VOUCHER_ENTITY_
    FETCHERS type), most visibly on `force_full=True`'s real historical
    floor date, where the window is years wide rather than the ~10-day
    incremental case. A range inside one month still yields exactly one
    window — no behavior change for normal day-to-day sync."""
    from agent_core.tally_history.voucher_detail_ingestion import _month_windows

    cursor_store = get_sync_cursor_store()
    from_date = from_date_override if from_date_override is not None else cursor_store.next_from_date(entity_type, force_full)
    t0 = time.monotonic()
    try:
        normalized: list[dict[str, Any]] = []
        for chunk_from, chunk_to in _month_windows(from_date, to_date):
            normalized.extend(fetch_and_normalize(chunk_from, chunk_to))
        result = _ingest_batch(entity_type, normalized, source_company)
        duration = time.monotonic() - t0
        cursor_store.record_attempt(
            entity_type,
            status="success",
            to_date=to_date,
            duration_seconds=duration,
            records_fetched=result["records_fetched"],
            records_added=result["records_added"],
        )
        result["from_date_used"] = from_date
        result["duration_seconds"] = round(duration, 2)
        by_entity.append(result)
    except Exception as e:  # noqa: BLE001 — one entity's failure must not abort the others
        duration = time.monotonic() - t0
        cursor_store.record_attempt(entity_type, status="error", to_date=None, duration_seconds=duration, error=str(e))
        errors.append(f"{entity_type}: {type(e).__name__}: {e}")


def run_ingestion(from_date: str | None = None, to_date: str | None = None, force_full: bool = False) -> dict[str, Any]:
    """Runs one ingestion pass across sales, purchases, stock, outstanding,
    and every voucher-shaped entity type, using ONLY the existing live
    connector (utils.tally_connector — no Excel-export path is touched by
    this phase). Returns exact aggregate + per-entity statistics; never
    raises for a normal "Tally not running" condition, and never
    fabricates records for any entity whose fetch fails.

    MASTER TASK v3, Part 2 — `from_date` now defaults to None (was a
    hardcoded "20220401"): leaving it unset makes EVERY date-ranged entity
    use its own independent incremental window from the sync cursor store
    (agent_core.tally_history.sync_cursor) — a small, bounded fetch, not
    the entire multi-year history, every single call. Passing an explicit
    `from_date` still works exactly as before (every entity uses that
    exact date, no cursor lookup) for a caller that genuinely wants a
    specific window. `force_full=True` is the explicit "I want the real
    full historical resync" escape hatch (same floor date every entity
    would have used before this phase) — intended for a deliberate manual
    action outside office hours, never the daily schedule's own default."""
    import utils.tally_connector as tally_connector
    from utils.tally_connector import (
        fetch_outstanding_live,
        fetch_payables_live,
        fetch_purchases_live,
        fetch_sales_live,
        fetch_stock_live,
        get_company_name,
        is_tally_running,
    )
    from utils.tally_company import (
        CompanyMismatchError,
        non_default_company_warning,
        target_company_context,
        verify_target_company,
    )

    started_at = datetime.now(timezone.utc).isoformat()

    if not is_tally_running():
        # Deliberately NOT sent to the activity log — Tally is expected to
        # be genuinely offline outside business hours on a shared laptop
        # (confirmed real deployment per MASTER_V3_PROGRESS.md's GATE 1
        # answers), so this is a routine, frequent, not-independently-
        # actionable occurrence; logging it every single time would bury
        # real failures in noise. The honest "last successful sync" time
        # (unaffected by this early return, since it only updates on a
        # real attempt) is what the Data Accuracy page should surface —
        # an in-app alert belongs there, gated on genuine sustained
        # staleness, not on any one offline moment.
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

    # MASTER TASK v3 — company-targeting fix. Verified BEFORE any fetch or
    # write happens, per the real incident this closes (see MASTER_V3_
    # PROGRESS.md's "CRITICAL CORRECTION" — a large share of Part 2's own
    # Tally-sourced numbers turned out to have been silently read from the
    # wrong company). Unlike TALLY_UNAVAILABLE above, THIS failure mode
    # IS logged — a wrong company being open is a surprising, actionable
    # condition, not a routine "Tally closed for the night" occurrence.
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
        _log_ingestion_run("TallyIngestion", result_payload)
        return result_payload

    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")

    by_entity: list[dict[str, Any]] = []
    errors: list[str] = []

    # Real bug fix, 2026-12-06 — every fetch below used to independently
    # default back to .env's configured company regardless of what was
    # just verified above, so a genuinely-open but non-default company
    # silently fetched zero records for everything (Tally rejected each
    # mis-scoped request; this module's own try/except turned that into
    # an empty result, not a logged error). target_company_context()
    # scopes every one of these calls to the SAME real, verified
    # `source_company` — see utils/tally_company.py's own docstring.
    with target_company_context(source_company):
        _run_dated_entity(
            "sales",
            lambda f, t: normalize_voucher_rows(fetch_sales_live(f, t), "Sales"),
            to_date, from_date, force_full, by_entity, errors, source_company,
        )
        _run_dated_entity(
            "purchase",
            lambda f, t: normalize_voucher_rows(fetch_purchases_live(f, t), "Purchase"),
            to_date, from_date, force_full, by_entity, errors, source_company,
        )

        # Stock/outstanding are "as of" snapshots, not date-ranged registers —
        # there is no real "from_date" for either (fetch_stock_live/
        # fetch_outstanding_live take only an as_on_date), so these two are
        # deliberately NOT routed through _run_dated_entity's cursor-window
        # logic; every call already was, and still is, a full current-state
        # fetch (cheap — current balances only, never historical). Still
        # timed and cursor-recorded for the same visibility guarantee.
        cursor_store = get_sync_cursor_store()
        for entity_type, fetch_fn, normalize_fn in (
            ("stock", lambda: fetch_stock_live(to_date), lambda df: normalize_stock_rows(df, to_date)),
            ("outstanding", lambda: fetch_outstanding_live(to_date), normalize_outstanding_rows),
            # Bills Payable (Phase B, Tally Full Accuracy, 2026-12-05) — same
            # "as of" snapshot shape as outstanding above; normalize_outstanding_rows
            # is reused as-is since fetch_payables_live() returns the IDENTICAL
            # column shape (party, ref_no, pending, due_date, overdue_days).
            ("payable", lambda: fetch_payables_live(to_date), normalize_outstanding_rows),
        ):
            t0 = time.monotonic()
            try:
                result = _ingest_batch(entity_type, normalize_fn(fetch_fn()), source_company)
                duration = time.monotonic() - t0
                cursor_store.record_attempt(
                    entity_type, status="success", to_date=to_date, duration_seconds=duration,
                    records_fetched=result["records_fetched"], records_added=result["records_added"],
                )
                result["duration_seconds"] = round(duration, 2)
                by_entity.append(result)
            except Exception as e:  # noqa: BLE001
                duration = time.monotonic() - t0
                cursor_store.record_attempt(entity_type, status="error", to_date=None, duration_seconds=duration, error=str(e))
                errors.append(f"{entity_type}: {type(e).__name__}: {e}")

        # Balance Sheet group totals — added 2026-12-07, when the owner
        # made the Balance Sheet ledger balance the HEADLINE outstanding
        # figure pending the accountant's confirmation. A headline figure
        # cannot be a live Tally call made on every page load, so it is
        # synced here alongside the bills it sits beside and persisted
        # with its own timestamp (see balance_sheet_totals.py). A failure
        # here is recorded but never fails the sync: the previously
        # stored value stays, and its `synced_at` makes the staleness
        # visible rather than blanking the dashboard.
        try:
            from agent_core.tally_history.balance_sheet_totals import fetch_and_store as _fetch_balance_sheet

            bs_result = _fetch_balance_sheet()
            if bs_result.get("status") != "OK":
                errors.append(f"balance_sheet_totals: {bs_result.get('reason')}")
            by_entity.append({
                "entity_type": "balance_sheet_totals",
                "records_fetched": bs_result.get("groups_stored", 0),
                "records_added": bs_result.get("groups_stored", 0),
                "duplicates_skipped": 0,
            })
        except Exception as e:  # noqa: BLE001
            errors.append(f"balance_sheet_totals: {type(e).__name__}: {e}")

        # Tally AI Agent phase — receipts/payments/journal/contra/returns, all
        # voucher-shaped (same normalize_voucher_rows() as sales/purchase
        # above), each independently incremental + cursor-recorded via the
        # same _run_dated_entity helper, matching the pattern above.
        for entity_type, fetch_fn_name in _VOUCHER_ENTITY_FETCHERS:
            fetch_fn = getattr(tally_connector, fetch_fn_name)
            _run_dated_entity(
                entity_type,
                lambda f, t, _fn=fetch_fn, _et=entity_type: normalize_voucher_rows(_fn(f, t), _et),
                to_date, from_date, force_full, by_entity, errors, source_company,
            )

    # Real bug fix, 2026-12-06 (continued) — every fetch above is now
    # correctly scoped to `source_company`, so this never causes a
    # silent zero-record run; it exists purely so an unusual-but-valid
    # company state is never reported as a quiet "OK" with no
    # explanation at all (see non_default_company_warning()'s own
    # docstring).
    non_default_warning = non_default_company_warning(source_company)
    if non_default_warning:
        errors.append(non_default_warning)

    completed_at = datetime.now(timezone.utc).isoformat()
    total_fetched = sum(e["records_fetched"] for e in by_entity)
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
    _log_ingestion_run("TallyIngestion", result_payload)
    return result_payload


def _log_ingestion_run(agent_name: str, result_payload: dict[str, Any]) -> None:
    """Global rule 15 — "every scheduled job... logs each run (duration,
    status, counts) to the activity log." Reuses the existing
    build_activity_log()/persist_activity_log() convention (agent_core.
    integrations.activity_logging) every other agent run already uses —
    this was previously the one piece of run_ingestion()'s own output that
    went nowhere durable (the FastAPI response was returned to whichever
    caller made the request and otherwise discarded). Logging failure must
    never fail the real ingestion result it's describing."""
    try:
        from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
        from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log

        status_map = {"OK": AgentStatus.SUCCESS, "PARTIAL_ERROR": AgentStatus.PARTIAL, "TALLY_UNAVAILABLE": AgentStatus.SKIPPED}
        agent_status = status_map.get(result_payload["status"], AgentStatus.FAILED)
        duration = None
        try:
            started = datetime.fromisoformat(result_payload["started_at"])
            completed = datetime.fromisoformat(result_payload["completed_at"])
            duration = (completed - started).total_seconds()
        except (KeyError, ValueError):
            pass

        result = AgentResult(
            status=agent_status,
            summary=(
                f"{agent_name}: {result_payload['records_added']} new of {result_payload['records_fetched']} "
                f"fetched across {len(result_payload['by_entity'])} entity type(s)"
                + (f" in {duration:.1f}s" if duration is not None else "")
            ),
            data={
                "records_fetched": result_payload["records_fetched"],
                "records_added": result_payload["records_added"],
                "duplicates_skipped": result_payload["duplicates_skipped"],
                "by_entity": result_payload["by_entity"],
                "duration_seconds": duration,
            },
            risk_level=RiskLevel.LOW,
            errors=result_payload.get("errors", []),
        )
        log = build_activity_log(
            agent_name=agent_name,
            trigger="scheduled",
            context_summary=f"started_at={result_payload.get('started_at')}",
            result=result,
        )
        persist_activity_log(log)
    except Exception:
        # Activity logging must never fail the real ingestion result.
        pass
