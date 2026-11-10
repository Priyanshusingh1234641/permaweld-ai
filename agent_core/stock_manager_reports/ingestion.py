"""The one real entry point for a daily stock manager report — called
by both the watched-folder poller and the desk4/md upload endpoint, so
there is exactly one ingestion code path, never two independently-
maintained copies. Validates, parses, resolves items against Tally
(reusing the SAME shared classifier Item 6 already built — never a
second physical/service decision), upserts dispatch rows, and saves
the versioned stock report.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_core.stock_manager_reports.dispatch_store import get_dispatch_store
from agent_core.stock_manager_reports.item_mapping import load_overrides, resolve_all
from agent_core.stock_manager_reports.parser import DispatchRow, parse_dispatch_sheet, parse_report_date, parse_stock_sheet
from agent_core.stock_manager_reports.store import get_stock_report_store
from agent_core.stock_manager_reports.validation import StockManagerFormatError, validate_workbook


def _real_tally_item_names() -> list[str]:
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    items = store.list_all("stock_item_master")
    return sorted({(r.get("data") or {}).get("name") for r in items if (r.get("data") or {}).get("name")})


def _build_item_group_index() -> dict[str, str]:
    from agent_core.tally_history.business_unit_classification import build_stock_item_group_index
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    return build_stock_item_group_index(store.list_all("stock_item_master"))


def _classify(tally_item_name: str | None, group_index: dict[str, str]) -> dict[str, Any]:
    if tally_item_name is None:
        return {"business_unit": None, "is_service_item": False}
    from agent_core.tally_history.business_unit_classification import classify_stock_item

    result = classify_stock_item(tally_item_name, group_index)
    return {"business_unit": result["business_unit"], "is_service_item": result["business_unit"] == "SERVICES"}


def _dispatch_row_to_dict(row: DispatchRow) -> dict[str, Any]:
    return {
        "inv_date": row.inv_date,
        "inv_no": row.inv_no,
        "customer": row.customer,
        "destination": row.destination,
        "product_raw": row.product_raw,
        "qty_raw": row.qty_raw,
        "line_items": [{"product_text": li.product_text, "qty_text": li.qty_text} for li in row.line_items],
        "needs_review": row.needs_review,
        "transporter": row.transporter,
        "lr_no": row.lr_no,
        "dkt_date": row.dkt_date,
        "delivery_date": row.delivery_date,
        "remarks": row.remarks,
        "tally_voucher_no": row.tally_voucher_no,
    }


def ingest_report(path: str | Path, source_file_name: str | None = None, uploaded_by: str | None = None) -> dict[str, Any]:
    """Raises StockManagerFormatError (never a bare exception) if the
    workbook doesn't match the expected format — the caller (upload
    route or folder poller) is responsible for surfacing that message
    to the human/log, never for guessing a fallback import."""
    path = str(path)
    source_file_name = source_file_name or Path(path).name

    validate_workbook(path)  # raises StockManagerFormatError with a clear message on mismatch
    report_date = parse_report_date(path)

    stock_items = parse_stock_sheet(path)
    tally_item_names = _real_tally_item_names()
    overrides = load_overrides()
    resolved_items = resolve_all(stock_items, tally_item_names, overrides=overrides)
    group_index = _build_item_group_index()
    for item in resolved_items:
        item.update(_classify(item["tally_item_name"], group_index))

    unresolved_count = sum(1 for i in resolved_items if i["tally_item_name"] is None)

    stock_store = get_stock_report_store()
    saved = stock_store.save_report(
        report_date=report_date,
        items=resolved_items,
        source_file_name=source_file_name,
        source_path=path,
        uploaded_by=uploaded_by,
    )

    dispatch_rows = parse_dispatch_sheet(path)
    dispatch_dicts = [_dispatch_row_to_dict(r) for r in dispatch_rows]
    dispatch_counts = get_dispatch_store().ingest_rows(dispatch_dicts, source_report_date=report_date.isoformat())
    dispatch_needs_review = sum(1 for r in dispatch_rows if r.needs_review)

    return {
        "status": "OK",
        "report_date": report_date.isoformat(),
        "source_file_name": source_file_name,
        "stock_item_count": len(resolved_items),
        "stock_unresolved_count": unresolved_count,
        "dispatch_rows_in_report": len(dispatch_dicts),
        "dispatch_new": dispatch_counts["new"],
        "dispatch_updated": dispatch_counts["updated"],
        "dispatch_unchanged": dispatch_counts["unchanged"],
        "dispatch_needs_review": dispatch_needs_review,
        "ingested_at": saved["ingested_at"],
    }
