"""Format validation for the stock manager's daily Excel workbook —
STEP 2's own "validate format; reject with a clear message if
different" requirement. Checked BEFORE any parsing is attempted, so a
genuinely different file (wrong template, a renamed sheet, a dropped
column) fails loudly and specifically rather than silently importing
garbage or crashing deep inside the parser.
"""
from __future__ import annotations

from typing import Any

import openpyxl

STOCK_SHEET_NAME = "Stock"
DISPATCH_SHEET_PREFIX = "Billing & Dispatch"  # the suffix encodes the FY (e.g. "26-2027") and changes every year

EXPECTED_DISPATCH_COLUMNS = [
    "Sl. No.", "Inv. Date", "Inv. No.", "Customer", "Place of Delivery",
    "Product", "Qty", "Courier/Transport", "Dkt. No.", "Dkt. Dt.", "Delivery Dt.", "Remarks",
]


class StockManagerFormatError(ValueError):
    """Raised with a clear, specific, human-readable message — never a
    bare exception a desk user can't act on."""


def _find_dispatch_sheet_name(sheet_names: list[str]) -> str | None:
    for name in sheet_names:
        if name.startswith(DISPATCH_SHEET_PREFIX):
            return name
    return None


def validate_workbook(path: str) -> dict[str, Any]:
    """Returns {"stock_sheet": "Stock", "dispatch_sheet": "Billing & ..."}
    on success. Raises StockManagerFormatError with a specific reason on
    any mismatch — never returns a partial/best-guess result."""
    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    except Exception as exc:  # noqa: BLE001 — any file-open failure is a format problem from this caller's point of view
        raise StockManagerFormatError(f"Could not open '{path}' as an Excel workbook: {exc}") from exc

    sheet_names = wb.sheetnames
    if STOCK_SHEET_NAME not in sheet_names:
        raise StockManagerFormatError(
            f"Expected a sheet named exactly {STOCK_SHEET_NAME!r} — found {sheet_names!r}. "
            "This does not look like the stock manager's usual report."
        )
    dispatch_sheet = _find_dispatch_sheet_name(sheet_names)
    if dispatch_sheet is None:
        raise StockManagerFormatError(
            f"Expected a sheet starting with {DISPATCH_SHEET_PREFIX!r} (the fiscal-year suffix is "
            f"expected to change each year) — found {sheet_names!r}."
        )

    stock_ws = wb[STOCK_SHEET_NAME]
    header_row = [stock_ws.cell(row=3, column=c).value for c in range(1, 18)]
    product_count = sum(1 for v in header_row if isinstance(v, str) and v.strip() == "Product")
    bal_qty_count = sum(1 for v in header_row if isinstance(v, str) and v.strip() == "Bal. Qty")
    if product_count < 3 or bal_qty_count < 3:
        raise StockManagerFormatError(
            f"'{STOCK_SHEET_NAME}' sheet's row 3 does not look like the usual header row "
            f"(expected 'Product' and 'Bal. Qty' 3 times each — found {product_count} and "
            f"{bal_qty_count}). The report's column layout may have changed."
        )
    title_cell = stock_ws.cell(row=2, column=1).value
    if not isinstance(title_cell, str) or "STOCK LIST" not in title_cell.upper():
        raise StockManagerFormatError(
            f"'{STOCK_SHEET_NAME}' sheet's A2 cell should read 'STOCK LIST on <date>' — found {title_cell!r}."
        )

    dispatch_ws = wb[dispatch_sheet]
    dispatch_header = [dispatch_ws.cell(row=1, column=c).value for c in range(1, len(EXPECTED_DISPATCH_COLUMNS) + 1)]
    dispatch_header_clean = [str(v).strip() if v is not None else None for v in dispatch_header]
    if dispatch_header_clean != EXPECTED_DISPATCH_COLUMNS:
        raise StockManagerFormatError(
            f"'{dispatch_sheet}' sheet's header row doesn't match the expected columns.\n"
            f"Expected: {EXPECTED_DISPATCH_COLUMNS}\nFound:    {dispatch_header_clean}"
        )

    return {"stock_sheet": STOCK_SHEET_NAME, "dispatch_sheet": dispatch_sheet}
