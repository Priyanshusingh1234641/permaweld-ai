"""Master-data sync — Complete TallyPrime Data Extraction phase.

Companion to ingestion.py's run_ingestion() (which covers VOUCHER-shaped
data: sales/purchase/receipt/payment/journal/contra/returns/stock/
outstanding). This module covers everything else TallyPrime exposes as a
named MASTER object: companies, groups, voucher types, stock groups/
categories, units, godowns, cost centres/categories, currencies, tax
units, ledger masters (the closest thing Tally has to a customer/
supplier master — see data_quality.py's previous NOT_AVAILABLE note,
corrected by this phase), and stock item masters.

Same architecture as run_ingestion(), reused exactly, not duplicated:
fetch (utils.tally_connector's new master fetch_*_live() functions) ->
normalize (normalize_master_rows()) -> stable key (keys.compute_stable_
key(), new master entity types added there) -> append-only store
(TallyHistoricalStore.append_records() — the SAME store run_ingestion()
already writes voucher/stock/outstanding records into, just different
entity_type values). Never fabricates a successful run: if Tally is
unreachable, returns TALLY_UNAVAILABLE with zero fetched/added records.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.normalize import normalize_master_rows
from agent_core.tally_history.store import get_tally_historical_store

# (entity_type, connector fetch function name) — every one of these is a
# thin wrapper over utils.tally_connector._fetch_collection_rows(), see
# that module. One failing category (e.g. a TYPE name TallyPrime doesn't
# recognize) never aborts the others — each is independently try/excepted,
# matching run_ingestion()'s own per-entity error isolation.
_MASTER_ENTITY_FETCHERS = (
    ("company", "fetch_companies_live"),
    ("group", "fetch_groups_live"),
    ("voucher_type", "fetch_voucher_types_live"),
    ("stock_group", "fetch_stock_groups_live"),
    ("stock_category", "fetch_stock_categories_live"),
    ("unit", "fetch_units_live"),
    ("godown", "fetch_godowns_live"),
    ("cost_centre", "fetch_cost_centres_live"),
    ("cost_category", "fetch_cost_categories_live"),
    ("currency", "fetch_currencies_live"),
    ("tax_unit", "fetch_tax_units_live"),
    ("ledger_master", "fetch_ledger_masters_live"),
    ("stock_item_master", "fetch_stock_item_masters_live"),
)


def _ingest_master_batch(entity_type: str, rows: list[dict[str, Any]], source_company: str, override_existing: bool = False) -> dict[str, Any]:
    # MASTER TASK v3 — company-targeting fix. Same additive, non-key
    # "source_company" stamp as ingestion.py's own _ingest_batch() — see
    # that function's docstring for the full reasoning. This is exactly
    # the mechanism that would have caught the real incident this fixes:
    # every master record ingested on 2026-10-15 (company/ledger_master/
    # stock_item_master/ledger_outstanding/stock_item_current) would have
    # carried the wrong company's name right there in the record.
    normalized = normalize_master_rows(rows)
    for record in normalized:
        record["source_company"] = source_company
    store = get_tally_historical_store()
    keys = [compute_stable_key(entity_type, r) for r in normalized]

    # MASTER TASK v3 — multi-company fix. Master data is keyed by name
    # alone (keys.py's STABLE_FIELDS) — append_records() is append-only,
    # so a SECOND company's ledger/group/stock-item sharing a name with
    # one already stored from an EARLIER company is silently DISCARDED,
    # never even transiently stored (confirmed live: ingesting company 2
    # right after company 1 skipped 5,368 of 5,574 master rows as
    # "duplicates" — not because they were truly unchanged, but because
    # the slot was already taken). override_existing=True means "this
    # company's view of current master data wins" — removes whatever is
    # currently stored under each of this batch's keys FIRST (regardless
    # of which company it came from), so the fresh row always lands.
    # Never used for voucher-shaped types (a real, distinct transaction
    # must never silently replace another — see company_merge.py's
    # resolve_voucher_overlap() for that different, deliberately
    # post-insert dedup instead).
    overridden = 0
    if override_existing:
        existing_keys = [k for k in keys if store.get_record(k) is not None]
        if existing_keys:
            overridden = store.remove_records(existing_keys)

    result = store.append_records(entity_type, normalized, keys, source="tally_master")
    # Snapshot manifest, 2026-12-06 — ledger_outstanding and
    # stock_item_current are current-state snapshots and are read back as
    # "what is true right now", so they need the same "which keys did
    # this run see" record the bill reports do. See ingestion.py's own
    # _record_snapshot_manifest() and snapshot_manifest.py's docstring.
    from agent_core.tally_history.ingestion import _record_snapshot_manifest

    _record_snapshot_manifest(entity_type, source_company, keys, store_dir=getattr(store, "_store_dir", None))
    result_dict = result.to_dict()
    result_dict["overridden"] = overridden
    return result_dict


def _company_mismatch_result(started_at: str, error: "CompanyMismatchError") -> dict[str, Any]:
    from agent_core.tally_history.ingestion import _log_ingestion_run

    result_payload = {
        "status": "COMPANY_MISMATCH",
        "started_at": started_at,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "records_fetched": 0,
        "records_added": 0,
        "duplicates_skipped": 0,
        "errors": [str(error)],
        "by_entity": [],
        "configured_company": error.configured,
        "actual_company": error.actual,
    }
    _log_ingestion_run("TallyMasterSync", result_payload)
    return result_payload


def run_master_sync(override_existing: bool = False) -> dict[str, Any]:
    """Runs one full master-data sync across every category in
    _MASTER_ENTITY_FETCHERS. Returns exact aggregate + per-entity
    statistics; never raises for "Tally not running", never fabricates
    records for a category whose fetch fails.

    override_existing=True (MASTER TASK v3 — multi-company fix): this
    sync's company's own current master data wins over whatever is
    already stored for a given name, even if that came from a different
    (e.g. older, closed) company — see _ingest_master_batch()'s own
    comment for the real incident this fixes. False (default) keeps the
    original append-only behavior for a single-company setup, where a
    same-named "duplicate" is genuinely just unchanged data."""
    import utils.tally_connector as tally_connector
    from utils.tally_connector import get_company_name, is_tally_running
    from utils.tally_company import (
        CompanyMismatchError,
        non_default_company_warning,
        target_company_context,
        verify_target_company,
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

    # MASTER TASK v3 — company-targeting fix. This is the exact function
    # whose 2026-10-15 run silently ingested company/ledger_master/
    # stock_item_master from the wrong company — see MASTER_V3_PROGRESS.
    # md's "CRITICAL CORRECTION". Verified BEFORE any fetch/write.
    try:
        source_company = verify_target_company(get_company_name)
    except CompanyMismatchError as e:
        return _company_mismatch_result(started_at, e)

    by_entity: list[dict[str, Any]] = []
    errors: list[str] = []

    # Real bug fix, 2026-12-06 — see ingestion.py's run_ingestion() own
    # comment for the full incident: every fetch_fn() call below used to
    # independently default back to .env's configured company regardless
    # of what was just verified above. target_company_context() scopes
    # every one of these calls to the SAME real, verified `source_company`.
    with target_company_context(source_company):
        for entity_type, fetch_fn_name in _MASTER_ENTITY_FETCHERS:
            try:
                fetch_fn = getattr(tally_connector, fetch_fn_name)
                rows = fetch_fn()
                result = _ingest_master_batch(entity_type, rows, source_company, override_existing=override_existing)
                result["records_fetched"] = len(rows)
                by_entity.append(result)
            except Exception as e:  # noqa: BLE001 — one entity's failure must not abort the others
                errors.append(f"{entity_type}: {type(e).__name__}: {e}")

    non_default_warning = non_default_company_warning(source_company)
    if non_default_warning:
        errors.append(non_default_warning)

    completed_at = datetime.now(timezone.utc).isoformat()
    total_fetched = sum(e.get("records_fetched", 0) for e in by_entity)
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
        "source_company": source_company,
    }


def run_stock_and_outstanding_sync(override_existing: bool = False) -> dict[str, Any]:
    """Complete TallyPrime Data Extraction phase, Tasks 4 & 5.

    override_existing — see run_master_sync()'s own docstring; same
    multi-company override, same reason (stock_item_current/
    ledger_outstanding are both name-keyed master-shaped data).

    stock_item_current: item-level CURRENT quantity/value via Tally's own
    $ClosingBalance/$ClosingValue/$ClosingRate on the StockItem object —
    never inferred from opening balances (fetch_stock_item_current_
    balances_live()).

    ledger_outstanding: the real, working substitute for the "Bills
    Receivable" report, which returns a bare empty envelope in this
    TallyPrime version/configuration regardless of parameters tried (also
    confirmed: a standalone TYPE=Bill TDL Collection is equally empty —
    bills are not reachable as a top-level object here). This is
    LEDGER-LEVEL (one row per Sundry Debtor/Creditor's $ClosingBalance),
    not bill-wise/ageing-bucketed — an honestly-labeled lesser substitute,
    not a replacement for a true bill-wise report if one is ever found."""
    from utils.tally_connector import fetch_groups_live, fetch_ledger_masters_live, fetch_stock_item_current_balances_live, get_company_name, is_tally_running
    from utils.tally_company import (
        CompanyMismatchError,
        non_default_company_warning,
        target_company_context,
        verify_target_company,
    )
    from agent_core.tally_history.outstanding_rollup import resolve_debtor_creditor_bucket

    started_at = datetime.now(timezone.utc).isoformat()
    if not is_tally_running():
        return {
            "status": "TALLY_UNAVAILABLE", "started_at": started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "records_fetched": 0, "records_added": 0, "duplicates_skipped": 0,
            "errors": ["Tally HTTP server is not reachable."], "by_entity": [],
        }

    # MASTER TASK v3 — company-targeting fix. This is the exact function
    # whose 2026-10-15 run silently ingested ledger_outstanding (the
    # ₹93,22,162.27 figure) and stock_item_current from the wrong company
    # — see MASTER_V3_PROGRESS.md's "CRITICAL CORRECTION". Verified
    # BEFORE any fetch/write.
    try:
        source_company = verify_target_company(get_company_name)
    except CompanyMismatchError as e:
        return _company_mismatch_result(started_at, e)

    by_entity: list[dict[str, Any]] = []
    errors: list[str] = []

    # Real bug fix, 2026-12-06 — see ingestion.py's run_ingestion() own
    # comment for the full incident. target_company_context() scopes
    # both fetches below to the SAME real, verified `source_company`.
    with target_company_context(source_company):
        try:
            rows = fetch_stock_item_current_balances_live()
            result = _ingest_master_batch("stock_item_current", rows, source_company, override_existing=override_existing)
            result["records_fetched"] = len(rows)
            by_entity.append(result)
        except Exception as e:  # noqa: BLE001
            errors.append(f"stock_item_current: {type(e).__name__}: {e}")

        try:
            all_ledgers = fetch_ledger_masters_live()
            # Owner decision (2026-11-05) — real bug found in STEP 2 verification:
            # company 2's chart of accounts nests Sundry Debtors/Creditors into
            # named industry sub-groups (Manufacturing, Metal, Auto, Fynsea, ...
            # confirmed live via fetch_groups_live()) — a flat `parent in (...)`
            # match silently excluded every ledger filed under one (e.g. "BMM
            # ISPAT LTD", parent="Manufacturing"), understating total
            # receivables/payables. Resolve the full group hierarchy instead —
            # see resolve_debtor_creditor_bucket()'s own docstring.
            all_groups = fetch_groups_live()
            group_index = {g.get("name"): g.get("parent") for g in all_groups if g.get("name")}
            outstanding_ledgers = [
                r for r in all_ledgers
                if resolve_debtor_creditor_bucket(r.get("parent"), group_index) in ("Sundry Debtors", "Sundry Creditors")
            ]
            result = _ingest_master_batch("ledger_outstanding", outstanding_ledgers, source_company, override_existing=override_existing)
            result["records_fetched"] = len(outstanding_ledgers)
            by_entity.append(result)
        except Exception as e:  # noqa: BLE001
            errors.append(f"ledger_outstanding: {type(e).__name__}: {e}")

    non_default_warning = non_default_company_warning(source_company)
    if non_default_warning:
        errors.append(non_default_warning)

    completed_at = datetime.now(timezone.utc).isoformat()
    return {
        "status": "OK" if not errors else "PARTIAL_ERROR",
        "started_at": started_at,
        "completed_at": completed_at,
        "source_company": source_company,
        "records_fetched": sum(e.get("records_fetched", 0) for e in by_entity),
        "records_added": sum(e["records_added"] for e in by_entity),
        "duplicates_skipped": sum(e["duplicates_skipped"] for e in by_entity),
        "errors": errors,
        "by_entity": by_entity,
    }
