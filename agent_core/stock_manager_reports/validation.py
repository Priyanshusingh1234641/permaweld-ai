"""Format validation for the stock manager's daily Excel workbook —
STEP 2's own "validate format; reject with a clear message if
different" requirement. Checked BEFORE any parsing is attempted, so a
genuinely different file (wrong template, a renamed sheet, a dropped
column) fails loudly and specifically rather than silently importing
garbage or crashing deep inside the parser.
"""
from __future__ import annotations

import logging
from typing import Any

import openpyxl

logger = logging.getLogger(__name__)

STOCK_SHEET_NAME = "Stock"
DISPATCH_SHEET_PREFIX = "Billing & Dispatch"  # the suffix encodes the FY (e.g. "26-2027") and changes every year

# Confirmed-seen past names for the stock sheet, in case the stock manager's
# tool renames it again — tried after an exact and case-insensitive match
# both fail, before falling back to a header-shape scan (see
# _resolve_stock_sheet_name below). Empty for now: no rename has been
# confirmed yet, but the list exists so one can be added without restructuring
# this resolution logic.
KNOWN_STOCK_SHEET_ALTERNATE_NAMES: tuple[str, ...] = ()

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


def _stock_header_mismatch_reason(ws: Any) -> str | None:
    """None if `ws` looks like the stock sheet (row 3's header + the A2
    title); otherwise a specific, human-readable reason it doesn't."""
    header_row = [ws.cell(row=3, column=c).value for c in range(1, 18)]
    product_count = sum(1 for v in header_row if isinstance(v, str) and v.strip() == "Product")
    bal_qty_count = sum(1 for v in header_row if isinstance(v, str) and v.strip() == "Bal. Qty")
    if product_count < 3 or bal_qty_count < 3:
        return (
            "row 3 does not look like the usual header row (expected 'Product' and 'Bal. Qty' 3 times each — "
            f"found {product_count} and {bal_qty_count})"
        )
    title_cell = ws.cell(row=2, column=1).value
    if not isinstance(title_cell, str) or "STOCK LIST" not in title_cell.upper():
        return f"A2 cell should read 'STOCK LIST on <date>' — found {title_cell!r}"
    return None


def _resolve_stock_sheet_name(wb: Any) -> str:
    """Finds the stock sheet by exact name first, then (logging a clear
    warning instead of letting a rename crash deep inside the parser as a
    bare "Worksheet not found") a case-insensitive match, then a known
    alternate name, then the first sheet whose layout matches the expected
    headers. Raises StockManagerFormatError if none of those finds anything
    — a genuinely unrecognizable file still fails loudly and specifically,
    per this module's own docstring."""
    sheet_names = wb.sheetnames
    if STOCK_SHEET_NAME in sheet_names:
        return STOCK_SHEET_NAME

    lowered = {name.lower(): name for name in sheet_names}
    if STOCK_SHEET_NAME.lower() in lowered:
        resolved = lowered[STOCK_SHEET_NAME.lower()]
        logger.warning(
            "Stock manager workbook has no sheet named exactly %r — using case-insensitive match %r instead.",
            STOCK_SHEET_NAME, resolved,
        )
        return resolved

    for alt in KNOWN_STOCK_SHEET_ALTERNATE_NAMES:
        if alt in sheet_names:
            logger.warning(
                "Stock manager workbook has no sheet named %r — using known alternate name %r instead.",
                STOCK_SHEET_NAME, alt,
            )
            return alt
        if alt.lower() in lowered:
            resolved = lowered[alt.lower()]
            logger.warning(
                "Stock manager workbook has no sheet named %r — using known alternate name %r (case-insensitive) instead.",
                STOCK_SHEET_NAME, resolved,
            )
            return resolved

    for name in sheet_names:
        if _stock_header_mismatch_reason(wb[name]) is None:
            logger.warning(
                "Stock manager workbook has no sheet named %r or any known alternate — falling back to sheet %r, "
                "whose layout matches the expected stock-sheet headers.",
                STOCK_SHEET_NAME, name,
            )
            return name

    raise StockManagerFormatError(
        f"Expected a sheet named exactly {STOCK_SHEET_NAME!r} (or a case-insensitive/known-alternate match, or any "
        f"sheet whose headers match the expected layout) — found {sheet_names!r}. This does not look like the "
        "stock manager's usual report."
    )


def validate_workbook(path: str) -> dict[str, Any]:
    """Returns {"stock_sheet": "Stock", "dispatch_sheet": "Billing & ..."}
    on success. Raises StockManagerFormatError with a specific reason on
    any mismatch — never returns a partial/best-guess result."""
    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    except Exception as exc:  # noqa: BLE001 — any file-open failure is a format problem from this caller's point of view
        raise StockManagerFormatError(f"Could not open '{path}' as an Excel workbook: {exc}") from exc

    sheet_names = wb.sheetnames
    stock_sheet = _resolve_stock_sheet_name(wb)
    dispatch_sheet = _find_dispatch_sheet_name(sheet_names)
    if dispatch_sheet is None:
        raise StockManagerFormatError(
            f"Expected a sheet starting with {DISPATCH_SHEET_PREFIX!r} (the fiscal-year suffix is "
            f"expected to change each year) — found {sheet_names!r}."
        )

    stock_ws = wb[stock_sheet]
    mismatch_reason = _stock_header_mismatch_reason(stock_ws)
    if mismatch_reason is not None:
        raise StockManagerFormatError(
            f"'{stock_sheet}' sheet's {mismatch_reason}. The report's column layout may have changed."
        )

    dispatch_ws = wb[dispatch_sheet]
    dispatch_header = [dispatch_ws.cell(row=1, column=c).value for c in range(1, len(EXPECTED_DISPATCH_COLUMNS) + 1)]
    dispatch_header_clean = [str(v).strip() if v is not None else None for v in dispatch_header]
    if dispatch_header_clean != EXPECTED_DISPATCH_COLUMNS:
        raise StockManagerFormatError(
            f"'{dispatch_sheet}' sheet's header row doesn't match the expected columns.\n"
            f"Expected: {EXPECTED_DISPATCH_COLUMNS}\nFound:    {dispatch_header_clean}"
        )

    return {"stock_sheet": stock_sheet, "dispatch_sheet": dispatch_sheet}
