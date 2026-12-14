"""Row-producing loaders for each analytics-store table.

Every function here returns (rows: list[dict], freshness: dict) and makes
no attempt to incrementally sync anything of its own — each is a plain,
re-runnable read against an already-durable source: agent_core.tally_
history's JSON store for everything Tally holds, or the app's own existing
Excel/JSON files for the three things Tally does not hold (dispatch,
tenders, quotations/POs). `freshness` is {"source": str, "updated_at":
iso-string|None} — None when a source is empty/missing, never a fabricated
timestamp.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Any

from agent_core.analytics_store.parsing import parse_compound_quantity, parse_money
from agent_core.tally_history.store import get_tally_historical_store

QUOTE_LOG_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations\quote_log.json"
DISPATCH_LOG_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\data\dispatch_log.json"


def _entity_freshness(entity_type: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    stamps = [r.get("ingested_at") for r in records if r.get("ingested_at")]
    return {"source": f"tally_history:{entity_type}", "updated_at": max(stamps) if stamps else None}


def _file_freshness(path: str) -> dict[str, Any]:
    if not os.path.exists(path):
        return {"source": path, "updated_at": None}
    mtime = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc).isoformat()
    return {"source": path, "updated_at": mtime}


def load_sales() -> tuple[list[dict], dict]:
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("sales"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("sales", records)


def load_purchase() -> tuple[list[dict], dict]:
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("purchase"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("purchase", records)


def load_receipt() -> tuple[list[dict], dict]:
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("receipt"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("receipt", records)


def load_payment() -> tuple[list[dict], dict]:
    """Phase B, Tally Full Accuracy (2026-12-05) — "payment" vouchers
    were already being ingested into the historical store (same
    _VOUCHER_ENTITY_FETCHERS pipeline as receipt/journal/contra/returns)
    but had no analytics_store loader at all, so no figure anywhere
    could ever use them. Same pattern as load_receipt() above, same
    shared cross-company dedup fix."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("payment"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("payment", records)


def load_sales_return() -> tuple[list[dict], dict]:
    """Credit Note (sales return) — Phase B, Tally Full Accuracy
    (2026-12-05). Same pattern as load_receipt()/load_payment(): already
    ingested, never had an analytics_store loader."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("sales_return"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("sales_return", records)


def load_purchase_return() -> tuple[list[dict], dict]:
    """Debit Note (purchase return) — same pattern as load_sales_return()."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("purchase_return"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("purchase_return", records)


def load_gst_monthly() -> tuple[list[dict], dict]:
    """Output vs. Input tax per month — Phase B, Tally Full Accuracy
    (2026-12-05). Built from the already-extracted `gst_detail` entity
    (agent_core.tally_history.gst_extraction), one row per calendar
    month. See build_gst_monthly_summary()'s own docstring for scope
    (legacy VAT/ITC-reversal ledgers excluded, disclosed not hidden)."""
    from agent_core.tally_history.gst_extraction import build_gst_monthly_summary

    store = get_tally_historical_store()
    rows = build_gst_monthly_summary(store)
    records = store.list_all("gst_detail")
    return rows, _entity_freshness("gst_detail", records)


def load_journal() -> tuple[list[dict], dict]:
    """Journal vouchers — same pattern as load_sales_return()."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_voucher_records(store.list_all("journal"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("journal", records)


def _flatten_voucher_detail_lines(entity_type: str) -> tuple[list[dict], dict]:
    """sales_detail / purchase_detail — one row per inventory line item.
    A voucher with no inventory_entries at all (common for non-invoice-
    shaped vouchers, e.g. import purchases booked without a stock line)
    contributes zero rows here, never a fabricated placeholder line."""
    store = get_tally_historical_store()
    records = store.list_all(entity_type)
    rows: list[dict] = []
    for rec in records:
        data = rec["data"]
        for line in data.get("inventory_entries") or []:
            rows.append({
                "date": data.get("date"),
                "voucher_no": data.get("voucher_no"),
                "vch_type": data.get("vch_type"),
                "party": data.get("party"),
                "canonical_customer_id": data.get("canonical_customer_id"),
                "stock_item_name": line.get("stock_item_name"),
                "actual_qty": line.get("actual_qty"),
                "rate_display": line.get("rate_display"),
                "amount": line.get("amount"),
            })
    return rows, _entity_freshness(entity_type, records)


def load_sales_detail_lines() -> tuple[list[dict], dict]:
    return _flatten_voucher_detail_lines("sales_detail")


def load_purchase_detail_lines() -> tuple[list[dict], dict]:
    return _flatten_voucher_detail_lines("purchase_detail")


def load_ledger_master() -> tuple[list[dict], dict]:
    store = get_tally_historical_store()
    records = store.list_all("ledger_master")
    rows = []
    for rec in records:
        d = dict(rec["data"])
        d["opening_balance_value"] = parse_money(d.get("opening_balance"))
        d["closing_balance_value"] = parse_money(d.get("closing_balance"))
        rows.append(d)
    return rows, _entity_freshness("ledger_master", records)


def load_ledger_outstanding() -> tuple[list[dict], dict]:
    """The pre-existing ledger-level outstanding substitute (one row per
    Sundry Debtor/Creditor's $ClosingBalance) — see MASTER_V3_PROGRESS.md's
    "three different outstanding figures" finding. Kept alongside the
    bill-wise `outstanding` table below, not merged into it: these answer
    different questions and must not be silently collapsed into one
    number.

    Real bug found 2026-11-10 (Part 3 review): this table's own `parent`
    column is each ledger's IMMEDIATE Tally group — NOT reliable on its
    own for "who owes us" filtering, for two real reasons confirmed live:
    (a) a real debtor can sit under a nested industry sub-group (e.g.
    "Demo Customer 42" -> parent "Manufacturing", not "Sundry Debtors"
    directly — the exact gap `resolve_debtor_creditor_bucket()` was
    already built to close for smart_accounts.py's own authoritative
    outstanding path, see its docstring); (b) this table deliberately
    holds BOTH debtors AND creditors in one place (by design, per this
    function's own docstring above), so a caller that doesn't
    distinguish them can rank a real vendor payable alongside real
    customer receivables (confirmed live: "VALV TECHNOLOGIES PRIVATE
    LIMITED", parent "Sundry Creditors", was appearing in a "top debtors"
    ranking). `debtor_creditor_bucket` resolves the full group hierarchy
    the exact same way (`resolve_debtor_creditor_bucket()`, reused not
    reinvented, fed from this same historical store's own `group` entity
    type — no live Tally call needed here) so `query_metric.py`'s
    outstanding_amount can finally filter on it instead of the raw,
    unreliable `parent`.

    Scoped to the current company's latest sync run, 2026-12-06 — the
    SAME append-only-snapshot bug the bill-wise tables had, in the same
    store. Measured live before the fix: 3,033 rows from the current
    company's 2026-12-06 run, plus 82 rows carried from a 2024 company
    file and 168 from the 2025-2026 one, all summed together by every
    consumer. Scoped, ledger-level debtors come to Rs 1,23,98,900.68
    against Tally's own Balance Sheet Rs 1,22,96,036.68 (0.8%);
    unscoped it read Rs 1,28,32,914.36. `dedupe_cross_company_ledger_
    records()` could not catch this — it collapses same-NAME ledgers
    across companies, and a prior year's ledger that no longer exists in
    the current books has no current-company counterpart to collapse
    into."""
    from agent_core.tally_history.bills_current import latest_snapshot_records
    from agent_core.tally_history.outstanding_rollup import resolve_debtor_creditor_bucket

    store = get_tally_historical_store()
    records, company, synced_at = latest_snapshot_records("ledger_outstanding", store=store)
    group_records = store.list_all("group")
    group_index = {g["data"]["name"]: g["data"].get("parent") for g in group_records if g["data"].get("name")}
    rows = []
    for rec in records:
        d = dict(rec["data"])
        d["closing_balance_value"] = parse_money(d.get("closing_balance"))
        d["debtor_creditor_bucket"] = resolve_debtor_creditor_bucket(d.get("parent"), group_index)
        rows.append(d)
    return rows, {
        "source": f"tally_history:ledger_outstanding (latest run, {company or 'no company configured'})",
        "updated_at": synced_at,
    }


def _load_current_bills_table(entity_type: str) -> tuple[list[dict], dict]:
    """Bill-wise receivables/payables, reduced to the LATEST SYNC RUN of
    the CURRENT company — see agent_core/tally_history/bills_current.py
    for the full measurement of what this fixes.

    Changed 2026-12-06 (owner: "make Outstanding exact from live Tally").
    This previously passed the whole append-only store through
    `dedupe_cross_company_bill_records()`, which only collapses records
    that are byte-identical across company files. That is the wrong
    reduction for a SNAPSHOT report: a bill whose pending amount changed
    appends a SECOND record (its stable key includes `pending`), and a
    prior financial year's company file keeps its own still-open bills —
    so both stacked on top of the current position. Measured live: 376
    raw records summing Rs 3,84,97,946.31, against the Rs 1,23,89,053.08
    that Tally's own Bills Receivable report actually returns. Now exact
    to the paisa against that report.

    An empty result is honest and reported as such (zero rows means
    build.py does not create the table, and every consumer must then show
    "Not available") — never a fallback to another company, another run,
    or any Excel file."""
    from agent_core.tally_history.bills_current import latest_snapshot_records

    # Pass THIS module's own resolved store through, never let
    # latest_snapshot_records() reach for the global one: every loader
    # test patches `loaders.get_tally_historical_store`, and a helper
    # that resolved its own store would silently read the real
    # data/tally_history/ instead of the test's isolated fixture.
    records, company, synced_at = latest_snapshot_records(entity_type, store=get_tally_historical_store())
    rows = [dict(r["data"]) for r in records if (r.get("data") or {}).get("party")]
    return rows, {
        "source": f"tally_history:{entity_type} (latest run, {company or 'no company configured'})",
        "updated_at": synced_at,
    }


def load_balance_sheet_totals() -> tuple[list[dict], dict]:
    """Tally's own Balance Sheet group totals — Sundry Debtors and Sundry
    Creditors — as synced by agent_core/tally_history/
    balance_sheet_totals.py.

    Added 2026-12-07, when the owner made the ledger balance the HEADLINE
    outstanding figure pending the accountant's confirmation. It has to
    be queryable alongside the bill register, or PermaBot could state the
    bill-wise total and the ledger balance only by reaching outside SQL
    for one of them — which is exactly how two figures drift apart in an
    answer.

    One row per (company, group). Empty until the first sync, which is
    honest: build.py then creates no table and the view reports it
    unavailable rather than inventing a zero."""
    from agent_core.tally_history.balance_sheet_totals import DEFAULT_STORE_DIR, DEFAULT_STORE_FILE

    path = os.path.join(str(DEFAULT_STORE_DIR), DEFAULT_STORE_FILE)
    if not os.path.exists(path):
        return [], {"source": "tally_balance_sheet", "updated_at": None}
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except Exception:  # noqa: BLE001 — a corrupt file is "nothing synced yet", never a crash
        return [], {"source": "tally_balance_sheet", "updated_at": None}

    rows: list[dict] = []
    for company, groups in (payload.get("companies") or {}).items():
        for group, entry in (groups or {}).items():
            if not isinstance(entry, dict) or entry.get("amount") is None:
                continue
            rows.append({
                "source_company": company,
                "group_name": group,
                "amount": float(entry["amount"]),
                "synced_at": entry.get("synced_at"),
            })
    updated = max((r["synced_at"] for r in rows if r.get("synced_at")), default=None)
    return rows, {"source": "tally_balance_sheet", "updated_at": updated}


def load_outstanding() -> tuple[list[dict], dict]:
    """Bill-wise outstanding — Tally's own "Bills Receivable" report,
    party-wise and bill-wise with Tally's own already-computed ageing."""
    return _load_current_bills_table("outstanding")


def load_payable() -> tuple[list[dict], dict]:
    """Bill-wise payables — Tally's own "Bills Payable" report, the exact
    mirror of load_outstanding() above."""
    return _load_current_bills_table("payable")


def _current_snapshot_records(entity_type: str):
    """The records the LATEST sync of a snapshot entity actually returned,
    falling back to every record when no manifest exists yet.

    Added 2026-12-13 for the SAME bug the 7 PM report had: `stock_item_
    current` is keyed by `name` alone and the store is append-only, so an
    item RENAMED in Tally leaves its pre-rename record behind and gets
    counted twice. Measured live — "JF5X-8-25MM  REPAIR KIT" renamed to
    "JF5X-8-25MM  REPAIR KIT( Without Orifice)", both rows holding 15
    No's / Rs 69,830.42, so TLV Traps read Rs 30,55,596.79 against
    Tally's Rs 29,85,766.37.

    Fixing only agent_core/tally_history/stock_summary.py would have left
    PermaBot and every analytics-store stock figure still double-counting
    while the PDF report read correctly — two sources of truth
    disagreeing by Rs 69,830.42, which is worse than one wrong number.

    The fallback matters: an empty snapshot must never be mistaken for
    "the business holds no stock"."""
    from agent_core.tally_history.bills_current import latest_snapshot_records
    from agent_core.tally_history.snapshot_manifest import SNAPSHOT_ENTITY_TYPES

    store = get_tally_historical_store()
    if entity_type not in SNAPSHOT_ENTITY_TYPES:
        return store.list_all(entity_type)
    records, _company, _synced_at = latest_snapshot_records(entity_type, store=store)
    return records or store.list_all(entity_type)


def _flatten_stock(entity_type: str, balance_field: str) -> tuple[list[dict], dict]:
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records

    records = dedupe_cross_company_ledger_records(_current_snapshot_records(entity_type))
    rows = []
    for rec in records:
        d = dict(rec["data"])
        qty, unit = parse_compound_quantity(d.get(balance_field))
        d[f"{balance_field}_qty"] = qty
        d[f"{balance_field}_unit"] = unit
        rows.append(d)
    return rows, _entity_freshness(entity_type, records)


def load_stock_item_current() -> tuple[list[dict], dict]:
    rows, freshness = _flatten_stock("stock_item_current", "closing_balance")
    for row in rows:
        row["closing_value_amount"] = parse_money(row.get("closing_value"))
    return rows, freshness


def load_stock_item_master() -> tuple[list[dict], dict]:
    rows, freshness = _flatten_stock("stock_item_master", "opening_balance")
    for row in rows:
        row["opening_value_amount"] = parse_money(row.get("opening_value"))
    return rows, freshness


def _canonical_id_for(raw_name: str | None, match_cache: dict[str, str | None]) -> str | None:
    """Read-only best-effort lookup against EXISTING canonical customers
    only (agent_core.customer_identity.matcher.match_customer) — never
    creates a new identity. This loader runs on every analytics-store
    rebuild; a side-effecting resolver would create spurious identities on
    every rebuild for any name that never got a human review. An unmatched
    name is left as None here, not fabricated."""
    if not raw_name:
        return None
    if raw_name in match_cache:
        return match_cache[raw_name]
    from agent_core.customer_identity.matcher import EXACT, match_customer
    from agent_core.customer_identity.store import get_customer_identity_store

    result = match_customer(raw_name, get_customer_identity_store())
    canonical_id = result.canonical_customer_id if result.status == EXACT else None
    match_cache[raw_name] = canonical_id
    return canonical_id


def load_tenders() -> tuple[list[dict], dict]:
    from utils.tender_loader import get_combined_tender_df

    # utils/tender_loader.py prints emoji status lines (pre-existing,
    # unrelated to this phase) that raise UnicodeEncodeError when stdout
    # is not UTF-8 (the plain-console default on this Windows
    # environment) — confirmed live. Reconfiguring stdout/stderr here
    # (not editing that module) avoids a load failure over cosmetic
    # console output; errors="replace" so a genuinely unprintable
    # character degrades to "?" instead of crashing the rebuild.
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    df = get_combined_tender_df()
    if df is None or df.empty:
        return [], {"source": "utils.tender_loader.get_combined_tender_df", "updated_at": None}
    cache: dict[str, str | None] = {}
    rows = []
    for row in df.to_dict(orient="records"):
        row = dict(row)
        row["canonical_customer_id"] = _canonical_id_for(row.get("client_name"), cache)
        rows.append(row)
    # tenders live in Excel files with no per-row sync timestamp of their
    # own — the source_status.json manifest's own refresh time is the
    # closest honest freshness signal available; fall back to file mtime.
    freshness = _tender_source_freshness()
    return rows, freshness


def _tender_source_freshness() -> dict[str, Any]:
    status_path = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\source_status.json"
    if os.path.exists(status_path):
        try:
            with open(status_path, encoding="utf-8") as f:
                status = json.load(f)
            updated = status.get("last_refreshed") or status.get("updated_at")
            if updated:
                return {"source": status_path, "updated_at": updated}
        except Exception:
            pass
    return _file_freshness(r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_data.xlsx")


def load_quotations() -> tuple[list[dict], dict]:
    if not os.path.exists(QUOTE_LOG_PATH):
        return [], {"source": QUOTE_LOG_PATH, "updated_at": None}
    try:
        with open(QUOTE_LOG_PATH, encoding="utf-8") as f:
            log = json.load(f)
    except Exception:
        return [], {"source": QUOTE_LOG_PATH, "updated_at": None}
    cache: dict[str, str | None] = {}
    rows = []
    for entry in log:
        entry = dict(entry)
        entry["canonical_customer_id"] = _canonical_id_for(entry.get("client"), cache)
        rows.append(entry)
    return rows, _file_freshness(QUOTE_LOG_PATH)


# ---------------------------------------------------------------------------
# PermaBot "answer any business question" tables, 2026-12-06.
#
# Everything below exists because the ask-anything assistant needs to JOIN
# against these concepts in SQL, and until now they only existed either as
# a Python-side JSON store (customer identity) or as a field buried inside
# a voucher record (per-voucher GST). No new source of truth is
# introduced: each loader is a plain read of an already-durable source,
# exactly like every loader above it.
# ---------------------------------------------------------------------------


def load_customers() -> tuple[list[dict], dict]:
    """One row per REAL canonical customer (agent_core.customer_identity's
    own store — the authoritative identity system, read-only here).

    Needed because every voucher table carries `canonical_customer_id`
    but nothing in the database could turn one into a human-readable
    name: query_metric.py has to do that in Python afterwards
    (_resolve_customer_display_names()), which a SQL query cannot. With
    this table a by-customer ranking is one plain JOIN.

    `get_customer_identity_store().list_customers()` is used (NOT
    list_all_canonical()) so our own bank/cash/internal ledgers are
    excluded, exactly as every other customer-facing consumer already
    does — see that method's own docstring.

    `state`/`gstin` are enriched from Tally's ledger_master where the
    display name matches a real ledger exactly; left NULL when there is
    no exact match, never guessed from a similar name."""
    from agent_core.customer_identity.store import get_customer_identity_store

    store = get_customer_identity_store()
    records = store.list_customers()

    tally_store = get_tally_historical_store()
    ledger_index: dict[str, dict[str, Any]] = {}
    for rec in tally_store.list_all("ledger_master"):
        name = rec["data"].get("name")
        if name:
            ledger_index.setdefault(name, rec["data"])

    rows: list[dict] = []
    for record in records:
        ledger = ledger_index.get(record.display_name) or {}
        rows.append({
            "canonical_customer_id": record.canonical_customer_id,
            "customer_name": record.display_name,
            "normalized_customer_name": record.normalized_customer_name,
            "alias_count": len(record.aliases),
            "state": ledger.get("state") or None,
            "gstin": ledger.get("gstin") or None,
            "first_seen": record.first_seen or None,
            "last_seen": record.last_seen or None,
        })
    updated_at = max((r["last_seen"] for r in rows if r.get("last_seen")), default=None)
    return rows, {"source": "customer_identity:canonical", "updated_at": updated_at}


def load_suppliers() -> tuple[list[dict], dict]:
    """One row per Tally ledger that resolves to the Sundry Creditors
    side of the real group hierarchy — i.e. our suppliers/vendors.

    Needed because there was NO supplier concept anywhere in the
    analytics store: confirmed live in the diagnosis, "Who are our top 5
    suppliers?" had no aggregate source at all (get_purchase_history
    answers for ONE named party, and query_metric's "customer" dimension
    over the purchase table groups by canonical_customer_id, which is
    populated by the same customer-identity resolver and has no
    supplier/customer distinction of its own).

    Group membership is resolved with the EXISTING
    resolve_debtor_creditor_bucket() walk up the real group hierarchy
    (reused, not reinvented — see its docstring for the real multi-level
    sub-group problem it already solves), so a supplier nested under a
    named trade-creditor sub-group is still included and a customer is
    always excluded."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records
    from agent_core.tally_history.outstanding_rollup import resolve_debtor_creditor_bucket

    store = get_tally_historical_store()
    records = dedupe_cross_company_ledger_records(store.list_all("ledger_master"))
    group_index = {g["data"]["name"]: g["data"].get("parent") for g in store.list_all("group") if g["data"].get("name")}

    rows: list[dict] = []
    for rec in records:
        d = rec["data"]
        bucket = resolve_debtor_creditor_bucket(d.get("parent"), group_index)
        if bucket != "Sundry Creditors":
            continue
        rows.append({
            "supplier_name": d.get("name"),
            "tally_group": d.get("parent"),
            "state": d.get("state") or None,
            "gstin": d.get("gstin") or None,
            # Tally's own sign convention: a creditor's closing balance is
            # negative when we OWE them. Kept raw here (never flipped) so
            # the view layer can present a documented, positive
            # "amount_we_owe" without this table lying about what Tally
            # actually holds.
            "closing_balance_value": parse_money(d.get("closing_balance")),
        })
    return rows, _entity_freshness("ledger_master", records)


def load_products() -> tuple[list[dict], dict]:
    """One row per real Tally stock item, with its product GROUP (Tally's
    own stock-group hierarchy — "OMEGA 85 5KG" -> "OMEGA") and its
    opening/closing position.

    Needed because "top 5 products" was answerable only at the
    product-GROUP level before this: confirmed live in the diagnosis,
    the assistant correctly reported that "this system doesn't support a
    finer, individual-SKU breakdown". The item name itself was always
    present on sales_detail_lines; what was missing was a product
    dimension table to join it to (group, unit, current position), so a
    per-item answer could state the unit and family it belongs to."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records

    store = get_tally_historical_store()
    current = dedupe_cross_company_ledger_records(_current_snapshot_records("stock_item_current"))
    master = dedupe_cross_company_ledger_records(store.list_all("stock_item_master"))

    opening_index: dict[str, dict[str, Any]] = {}
    for rec in master:
        d = rec["data"]
        if d.get("name"):
            opening_index.setdefault(d["name"], d)

    rows: list[dict] = []
    seen: set[str] = set()
    for rec in current:
        d = rec["data"]
        name = d.get("name")
        if not name or name in seen:
            continue
        seen.add(name)
        closing_qty, closing_unit = parse_compound_quantity(d.get("closing_balance"))
        opening = opening_index.get(name) or {}
        opening_qty, opening_unit = parse_compound_quantity(opening.get("opening_balance"))
        rows.append({
            "product_name": name,
            "product_group": d.get("parent") or None,
            "base_units": d.get("base_units") or closing_unit or opening_unit,
            "opening_qty": opening_qty,
            "opening_value": parse_money(opening.get("opening_value")),
            "closing_qty": closing_qty,
            "closing_value": parse_money(d.get("closing_value")),
            "closing_rate": d.get("closing_rate") or None,
        })
    # An item that exists only in the master (no current snapshot row) is
    # still a real product — included with a NULL closing position rather
    # than silently dropped.
    for rec in master:
        d = rec["data"]
        name = d.get("name")
        if not name or name in seen:
            continue
        seen.add(name)
        opening_qty, opening_unit = parse_compound_quantity(d.get("opening_balance"))
        rows.append({
            "product_name": name,
            "product_group": d.get("parent") or None,
            "base_units": d.get("base_units") or opening_unit,
            "opening_qty": opening_qty,
            "opening_value": parse_money(d.get("opening_value")),
            "closing_qty": None,
            "closing_value": None,
            "closing_rate": None,
        })
    return rows, _entity_freshness("stock_item_current", current)


# Tally books GST as ordinary ledger entries on the voucher, named by
# convention. Matched on the ledger NAME's own words (CGST/SGST/IGST/CESS
# as whole words), never on a substring that could catch an unrelated
# ledger. Anything that matches none of these is "other" and is reported
# as such — never silently folded into a tax bucket.
_TAX_LEDGER_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    ("cgst", re.compile(r"\bcgst\b", re.IGNORECASE)),
    ("sgst", re.compile(r"\b(?:sgst|utgst)\b", re.IGNORECASE)),
    ("igst", re.compile(r"\bigst\b", re.IGNORECASE)),
    ("cess", re.compile(r"\bcess\b", re.IGNORECASE)),
)


def _flatten_voucher_tax(entity_type: str) -> tuple[list[dict], dict]:
    """One row per voucher: its taxable (inventory) value, each GST
    component, and the party-ledger total — all read straight off the
    voucher's OWN ledger_entries, never derived from a tax-rate guess.

    Why this table exists: the owner's data-layer requirement names GST
    as a column of the sales-line table, but Tally does not hold GST per
    inventory LINE — it holds it per voucher, as separate ledger entries
    (confirmed live: a real sales voucher carries "SGST PAYABLE" /
    "CGST PAYABLE" entries alongside its inventory line). Keeping the
    tax at its real voucher grain here, rather than inventing a per-line
    split in the data itself, is the honest shape; the line view then
    exposes a clearly-named, clearly-documented proportional allocation
    for callers that genuinely need a per-line figure."""
    store = get_tally_historical_store()
    records = store.list_all(entity_type)
    rows: list[dict] = []
    for rec in records:
        data = rec["data"]
        buckets = {"cgst": 0.0, "sgst": 0.0, "igst": 0.0, "cess": 0.0, "other": 0.0}
        party_total = 0.0
        for entry in data.get("ledger_entries") or []:
            amount = entry.get("amount")
            if not isinstance(amount, (int, float)):
                continue
            if str(entry.get("is_party_ledger", "")).strip().lower() == "yes":
                party_total += abs(float(amount))
                continue
            name = str(entry.get("ledger_name") or "")
            for bucket, pattern in _TAX_LEDGER_PATTERNS:
                if pattern.search(name):
                    buckets[bucket] += abs(float(amount))
                    break
            else:
                buckets["other"] += float(amount)
        taxable = sum(
            abs(float(line.get("amount")))
            for line in (data.get("inventory_entries") or [])
            if isinstance(line.get("amount"), (int, float))
        )
        rows.append({
            "date": data.get("date"),
            "voucher_no": data.get("voucher_no"),
            "vch_type": data.get("vch_type"),
            "party": data.get("party"),
            "canonical_customer_id": data.get("canonical_customer_id"),
            "party_gstin": data.get("party_gstin") or None,
            "place_of_supply": data.get("place_of_supply") or None,
            "is_cancelled": data.get("is_cancelled") or None,
            "taxable_value": taxable,
            "cgst_amount": buckets["cgst"],
            "sgst_amount": buckets["sgst"],
            "igst_amount": buckets["igst"],
            "cess_amount": buckets["cess"],
            "total_tax_amount": buckets["cgst"] + buckets["sgst"] + buckets["igst"] + buckets["cess"],
            "other_ledger_amount": buckets["other"],
            "voucher_total": party_total,
            "line_count": len(data.get("inventory_entries") or []),
        })
    return rows, _entity_freshness(entity_type, records)


def load_sales_tax() -> tuple[list[dict], dict]:
    return _flatten_voucher_tax("sales_detail")


def load_purchase_tax() -> tuple[list[dict], dict]:
    return _flatten_voucher_tax("purchase_detail")


def load_dispatch() -> tuple[list[dict], dict]:
    """data/dispatch_log.json today — thin (a handful of records) and has
    no customer field at all (see fastapi_service/services/dispatch_
    billing_register.py's own planned richer schema, not yet populated:
    data/dispatch_billing_register.json does not exist yet). Loaded as-is;
    this table will only become materially useful once that richer
    register is actually written to."""
    if not os.path.exists(DISPATCH_LOG_PATH):
        return [], {"source": DISPATCH_LOG_PATH, "updated_at": None}
    try:
        with open(DISPATCH_LOG_PATH, encoding="utf-8") as f:
            log = json.load(f)
    except Exception:
        return [], {"source": DISPATCH_LOG_PATH, "updated_at": None}
    rows = [dict(entry) for entry in log]
    return rows, _file_freshness(DISPATCH_LOG_PATH)


# ---------------------------------------------------------------------------
# Contribution engine, 2026-12-14 (the MD's brief)
# ---------------------------------------------------------------------------
def load_import_shipments() -> tuple[list[dict], dict]:
    """One row per IMPORT shipment, reconstructed from the purchase
    voucher and its freight/clearing journals.

    Why this is a loader and not a view: the shipment key, the USD amount
    and the exchange rate exist only inside the voucher NARRATION — Tally
    here has no currency master, no exchange-rate field and no
    bill-of-entry field (measured; see
    private_docs/CONTRIBUTION_DATA_CHECK.md). Parsing free text is not
    something a SQL view should do, so it happens once here and the views
    read structured columns.

    The row deliberately carries the landed-cost COMPONENTS and not a
    pre-computed total: v_import_shipments adds them up, so the golden
    eval can check the view's arithmetic against the components rather
    than against a column that already holds the answer.
    """
    from agent_core.contribution.shipments import build_shipments

    store = get_tally_historical_store()
    purchase_details = [dict(r["data"]) for r in store.list_all("purchase_detail")]
    journal_details = [dict(r["data"]) for r in store.list_all("journal_detail")]
    records = store.list_all("purchase_detail")

    rows = []
    for shipment in build_shipments(purchase_details, journal_details):
        row = shipment.to_row()
        # Drop the derived total and the raw narration: the total is the
        # view's job (see above), and the narration is free text that can
        # name a supplier and a dollar figure, so it has no business in a
        # queryable column PermaBot could echo verbatim.
        row.pop("landed_cost", None)
        row.pop("narration", None)
        # `date` as well as `shipment_date`: the golden eval's own
        # fiscal_year/month keys read a column literally named `date`
        # (eval_runner._key_series), so without this a grouping check
        # against this table cannot be expressed at all.
        row["date"] = row["shipment_date"]
        rows.append(row)
    return rows, _entity_freshness("purchase_detail", records)


def load_product_cost() -> tuple[list[dict], dict]:
    """One row per stock item we can cost, with the METHOD that produced
    it.

    An item absent from this table has no cost anywhere — that is the
    honest state for roughly half of last quarter's sales value, and the
    views report it as "not available" rather than zero.
    """
    from agent_core.contribution.engine import resolve_unit_costs
    from agent_core.contribution.service import _purchase_lines
    from agent_core.contribution.shipments import build_shipments
    from agent_core.contribution.templates import read_landed_costs

    store = get_tally_historical_store()
    records = store.list_all("purchase_detail")
    purchase_details = [dict(r["data"]) for r in records]
    journal_details = [dict(r["data"]) for r in store.list_all("journal_detail")]

    shipment_rows = [s.to_row() for s in build_shipments(purchase_details, journal_details)]
    landed = read_landed_costs()
    stock_rows = [dict(r["data"]) for r in store.list_all("stock_item_current")]
    costs = resolve_unit_costs(
        landed.rows, shipment_rows, _purchase_lines(purchase_details), stock_rows=stock_rows
    )

    rows = [cost.to_row() for cost in costs.values()]
    freshness = _entity_freshness("purchase_detail", records)
    freshness["source"] = "tally_history:purchase_detail + landed_costs.xlsx"
    return rows, freshness
