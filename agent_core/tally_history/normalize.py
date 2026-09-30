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
