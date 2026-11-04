"""Normalizes raw Tally connector DataFrames into a common record schema — Phase 27.

Reads ONLY the fields utils/tally_connector.py's own parsers
(_parse_vouchers, _parse_stock, _parse_outstanding) actually populate.
Adds no fabricated field and infers no value not present in the source row.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def normalize_voucher_rows(df: pd.DataFrame, vch_type: str) -> list[dict[str, Any]]:
    """sales / purchase — matches utils.tally_connector._parse_vouchers
    output columns exactly: date, voucher_no, party, vch_type, amount."""
    if df is None or df.empty:
        return []
    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        records.append({
            "date": _iso(row.get("date")),
            "voucher_no": str(row.get("voucher_no", "")).strip(),
            "party": str(row.get("party", "")).strip(),
            "vch_type": str(row.get("vch_type", vch_type)).strip(),
            "amount": float(row.get("amount") or 0),
        })
    return records


def normalize_stock_rows(df: pd.DataFrame, as_on_date: str) -> list[dict[str, Any]]:
    """stock — matches utils.tally_connector._parse_stock output columns
    exactly: product, quantity, rate, value. as_on_date is the report
    parameter passed to fetch_stock_live(), not a per-row Tally field —
    Stock Summary has no per-item date, so the sync's as-on date is the
    only usable time anchor for the whole snapshot."""
    if df is None or df.empty:
        return []
    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        records.append({
            "product": str(row.get("product", "")).strip(),
            "quantity": float(row.get("quantity") or 0),
            "rate": float(row.get("rate") or 0),
            "value": float(row.get("value") or 0),
            "as_on_date": str(as_on_date),
        })
    return records


def normalize_voucher_detail_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Complete TallyPrime Data Extraction phase — normalizer for
    utils.tally_connector.fetch_voucher_register_detail_live()'s rich,
    line-level output (ledger_entries + inventory_entries nested lists,
    narration, reference, GSTIN, place of supply). Only converts the
    voucher date to ISO (YYYYMMDD -> YYYY-MM-DD, matching every other
    entity type's date format in this store) — every other field,
    including the nested lists, passes through exactly as the connector
    produced it. Never invents a field; never collapses a line item."""
    if not rows:
        return []
    normalized: list[dict[str, Any]] = []
    for row in rows:
        clean = dict(row)
        raw_date = clean.get("date")
        if raw_date:
            try:
                clean["date"] = datetime.strptime(str(raw_date), "%Y%m%d").date().isoformat()
            except ValueError:
                pass  # left as the original raw text — never silently dropped
        normalized.append(clean)
    return normalized


def normalize_master_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Complete TallyPrime Data Extraction phase — shared normalizer for
    every master-data category (groups, voucher types, stock groups/
    categories, units, godowns, cost centres/categories, currencies, tax
    units, ledger masters, stock item masters). `rows` is already the
    clean {field_name: value} shape utils.tally_connector._fetch_
    collection_rows() returns — this only strips whitespace from string
    values and converts a blank string to None (Tally's XML renders an
    absent/blank field as an empty element, not omitted) so a genuinely
    missing value is never confused with a real empty string. Never
    invents a field, never drops one, never coerces a field to a type
    that would lose information (e.g. StockItem opening_balance stays
    the original compound "20 Kgs"-style text — see
    utils.tally_connector.fetch_stock_item_masters_live()'s own
    docstring)."""
    if not rows:
        return []
    normalized: list[dict[str, Any]] = []
    for row in rows:
        clean: dict[str, Any] = {}
        for k, v in row.items():
            if isinstance(v, str):
                v = v.strip()
                v = v if v else None
            clean[k] = v
        normalized.append(clean)
    return normalized


def normalize_outstanding_rows(df: pd.DataFrame) -> list[dict[str, Any]]:
    """outstanding — matches utils.tally_connector._parse_outstanding output
    columns exactly: party, ref_no, pending, due_date, overdue_days."""
    if df is None or df.empty:
        return []
    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        records.append({
            "party": str(row.get("party", "")).strip(),
            "ref_no": str(row.get("ref_no", "")).strip(),
            "pending": float(row.get("pending") or 0),
            "due_date": _iso(row.get("due_date")),
            "overdue_days": int(row.get("overdue_days") or 0),
        })
    return records
