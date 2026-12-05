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
    unreliable `parent`."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records
    from agent_core.tally_history.outstanding_rollup import resolve_debtor_creditor_bucket

    store = get_tally_historical_store()
    records = dedupe_cross_company_ledger_records(store.list_all("ledger_outstanding"))
    group_records = store.list_all("group")
    group_index = {g["data"]["name"]: g["data"].get("parent") for g in group_records if g["data"].get("name")}
    rows = []
    for rec in records:
        d = dict(rec["data"])
        d["closing_balance_value"] = parse_money(d.get("closing_balance"))
        d["debtor_creditor_bucket"] = resolve_debtor_creditor_bucket(d.get("parent"), group_index)
        rows.append(d)
    return rows, _entity_freshness("ledger_outstanding", records)


def load_outstanding() -> tuple[list[dict], dict]:
    """Bill-wise outstanding ("Bills Receivable"), via the real-schema fix
    in utils/tally_connector.py's _parse_outstanding() — see
    MASTER_V3_PROGRESS.md. Will be empty until the next scheduled sync
    ingests at least one real run after that fix; an empty table here is
    honest, not a bug in this loader."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_bill_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_bill_records(store.list_all("outstanding"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("outstanding", records)


def load_payable() -> tuple[list[dict], dict]:
    """Bill-wise Bills Payable (Sundry Creditors) — Phase B, Tally Full
    Accuracy (2026-12-05). Mirrors load_outstanding() exactly: same
    report shape (utils.tally_connector.fetch_payables_live(), the
    "Bills Payable" mirror of "Bills Receivable"), same cross-company
    dedup function (generic on data shape, not entity-type-specific)."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_bill_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_bill_records(store.list_all("payable"))
    rows = [dict(r["data"]) for r in records]
    return rows, _entity_freshness("payable", records)


def _flatten_stock(entity_type: str, balance_field: str) -> tuple[list[dict], dict]:
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records

    store = get_tally_historical_store()
    records = dedupe_cross_company_ledger_records(store.list_all(entity_type))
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
