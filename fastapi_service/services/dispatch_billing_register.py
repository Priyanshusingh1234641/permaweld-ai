"""Billing & Dispatch register — Sales/Dispatch Excel import, real-workbook
format ("Daily Stock Billing Details").

The actual "Billing & Dispatch" worksheet the business uses has NO rate or
amount column at all (Sl. No., Inv. Date, Inv. No., Customer, Place of
Delivery, Product, Qty, Courier/Transport, Dkt. No., Dkt. Dt., Delivery
Dt., Remarks only) — it is a dispatch/courier log, not a revenue record.
It therefore cannot be written into utils.data_entry.add_sales_entry()'s
"New Entries" sheet: that sheet's header row is fixed the first time it's
created (see utils/data_entry.py::append_to_excel() — any dict key that
isn't already a column header is silently DROPPED, never added), so
courier/docket/delivery-date/remarks fields would be silently lost, and
the existing Rate/Value columns would either go unfilled (read back as a
fabricated 0 by sales_loader's numeric coercion) or require inventing a
number this source genuinely does not have.

Rather than either of those, this is a wholly separate, additive JSON
store (same flat-list + atomic-write convention as services/
dispatch_ledger.py's own ledger/snapshot/quarantine files) that preserves
every field this format actually has, with rate explicitly recorded as
absent (never guessed) and flagged for manual review. It never touches
sales_data.xlsx, the Stock sheet, or any other real file.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime
from typing import Any

DATA_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data"
DISPATCH_BILLING_REGISTER_FILE = os.path.join(DATA_DIR, "dispatch_billing_register.json")

_LOCK = threading.Lock()


def _load_json_list(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _atomic_write(path: str, data: Any) -> None:
    """Same atomic-write guarantee as dispatch_ledger.py: write to a temp
    file in the SAME directory, then os.replace() it over the real path —
    a failure partway through never leaves the real register truncated or
    half-written."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp-{uuid.uuid4().hex}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    os.replace(tmp_path, path)


def composite_key(invoice_no: str, product: str, quantity_display: str, date_iso: str) -> str:
    """Uniqueness key for a billing/dispatch line. Deliberately keyed on
    (invoice_no, product, quantity, date) rather than invoice_no alone —
    the real workbook legitimately repeats the SAME invoice number across
    several lines (one invoice covering several products, e.g. 6 lines
    all 'O-035' with different products/quantities each) and those are
    genuinely new records, not duplicates or conflicts of each other."""
    raw = f"{invoice_no.strip().lower()}|{product.strip().lower()}|{quantity_display.strip().lower()}|{date_iso}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def list_entries() -> list[dict[str, Any]]:
    return _load_json_list(DISPATCH_BILLING_REGISTER_FILE)


def existing_keys_and_invoice_products(existing: list[dict[str, Any]]) -> tuple[set[str], dict[tuple[str, str], dict[str, Any]]]:
    """Returns (set of composite keys already recorded, {(invoice_no_lower,
    product_lower): entry}) — the latter is what lets a genuine correction
    (same invoice+product, different quantity/date) be detected as a
    conflict needing review, without flagging legitimate multi-product
    lines sharing one invoice number as conflicts of each other."""
    keys: set[str] = set()
    by_invoice_product: dict[tuple[str, str], dict[str, Any]] = {}
    for e in existing:
        key = e.get("composite_key")
        if key:
            keys.add(key)
        inv = str(e.get("invoice_no") or "").strip().lower()
        prod = str(e.get("product") or "").strip().lower()
        if inv and prod:
            by_invoice_product[(inv, prod)] = e
    return keys, by_invoice_product


def append_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Atomic append — read-modify-write under a single lock, same
    concurrency discipline as dispatch_ledger.create_dispatch_candidates().
    Entries already present (by composite_key) are never re-appended."""
    if not entries:
        return []
    with _LOCK:
        existing = _load_json_list(DISPATCH_BILLING_REGISTER_FILE)
        existing_keys = {e.get("composite_key") for e in existing}
        added: list[dict[str, Any]] = []
        for entry in entries:
            if entry.get("composite_key") in existing_keys:
                continue
            record = {
                "register_id": uuid.uuid4().hex,
                "recorded_at": datetime.now().isoformat(),
                **entry,
            }
            existing.append(record)
            existing_keys.add(entry.get("composite_key"))
            added.append(record)
        if added:
            _atomic_write(DISPATCH_BILLING_REGISTER_FILE, existing)
        return added
