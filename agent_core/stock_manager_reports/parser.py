"""Parses the stock manager's daily Excel workbook into structured
records — see reference/STOCK_MANAGER_INGESTION_PROGRESS.md (STEP 1)
for the full, read-only analysis these rules come from. Pure parsing
only: no I/O beyond reading the given workbook, no Tally lookups, no
item-name resolution (that's item_mapping.py, called separately by the
caller once these records exist).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as _date
from typing import Any

import openpyxl

from agent_core.stock_manager_reports.validation import StockManagerFormatError, validate_workbook

_STOCK_LIST_DATE_RE = re.compile(r"STOCK LIST on (\d{2})-(\d{2})-(\d{4})", re.IGNORECASE)
_MONTH_HEADER_RE = re.compile(r"^\d{4}[-\s]", re.IGNORECASE)


def fiscal_year_of(d: _date) -> str:
    """"2026-27" style — the SAME April-March convention already
    established everywhere else in this codebase
    (smart_accounts.py::_fiscal_year_bounds(), utils/sales_loader.py)."""
    start_year = d.year if d.month >= 4 else d.year - 1
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def _tally_voucher_fiscal_year_of(d: _date) -> str:
    """"26-27" style — Tally's own real voucher-number SERIES code, a
    genuinely different, shorter format than this module's own
    fiscal_year_of()/the rest of this codebase's "2026-27"-style fiscal-
    year LABEL convention. Confirmed live against every one of the
    1,558 real sales vouchers this app has ever ingested (STEP 2
    verification, 2026-11-10): ALL of them use the 2-digit form
    (PMB/24-25/..., PMB/25-26/..., PMB/26-27/... — zero exceptions,
    zero non-matching), never the 4-digit one. A STEP 1 analysis had
    claimed the 4-digit form worked, but that was never actually
    verified end-to-end against the real population — doing so live
    here (via agent_core.stock_manager_reports.tally_link's
    tally_link_confirmed check) found every single derived link coming
    back unconfirmed until this was fixed."""
    start_year = d.year if d.month >= 4 else d.year - 1
    return f"{str(start_year)[-2:]}-{str(start_year + 1)[-2:]}"


def derive_tally_voucher_no(inv_date: _date, inv_no: str) -> str:
    """Confirmed live, STEP 1/STEP 2: every real Tally sales voucher this
    app has ever ingested follows PMB/<2-digit-FY>/<suffix>, and <suffix>
    is exactly the stock manager's own "Inv. No." — this is a
    DETERMINISTIC derivation, never a fuzzy guess. The caller is
    responsible for checking this voucher_no actually exists in the
    real analytics store before treating the link as confirmed (see
    agent_core.stock_manager_reports.tally_link)."""
    return f"PMB/{_tally_voucher_fiscal_year_of(inv_date)}/{inv_no}"


@dataclass(frozen=True)
class StockReportItem:
    top_group: str
    sub_group: str | None
    code: str
    pack: str | None
    size: str | None
    grade: str | None
    opening_qty: float
    dispatched_qty: float
    current_qty: float  # "Bal. Qty" — the real current stock, see STEP 1's own finding


@dataclass(frozen=True)
class DispatchLineItem:
    product_text: str
    qty_text: str


@dataclass(frozen=True)
class DispatchRow:
    inv_date: str  # ISO YYYY-MM-DD
    inv_no: str
    customer: str
    destination: str | None
    product_raw: str
    qty_raw: str
    line_items: list[DispatchLineItem]
    needs_review: bool  # True when the multi-product split could not be done safely — see module docstring
    transporter: str | None
    lr_no: str | None
    dkt_date: str | None
    delivery_date: str | None
    remarks: str | None
    tally_voucher_no: str


def _to_float(v: Any) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return 0.0


def _is_header_row(vals: list[Any]) -> bool:
    first = vals[0]
    if first is None or isinstance(first, (int, float)):
        return False
    rest = vals[1:]
    return all(v is None or (isinstance(v, str) and v.strip() == "") for v in rest)


def parse_report_date(path: str) -> _date:
    """Reads the Stock sheet's own A2 title cell — the report's real,
    self-declared date, never the file's mtime or the current date. Goes
    through validate_workbook()'s own tolerant sheet-name resolution (case-
    insensitive / known-alternate / header-shape fallback), the same as
    parse_stock_sheet()/parse_dispatch_sheet() below — a bare wb["Stock"]
    here would bypass that tolerance and crash on a renamed sheet instead
    of logging a warning."""
    info = validate_workbook(path)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    ws = wb[info["stock_sheet"]]
    title = ws.cell(row=2, column=1).value
    match = _STOCK_LIST_DATE_RE.search(str(title or ""))
    if not match:
        raise StockManagerFormatError(f"Could not find a 'STOCK LIST on DD-MM-YYYY' date in the Stock sheet's A2 cell (got {title!r}).")
    dd, mm, yyyy = match.groups()
    return _date(int(yyyy), int(mm), int(dd))


def parse_stock_sheet(path: str) -> list[StockReportItem]:
    """STEP 1's own group-tracking + forward-fill rules, promoted to
    production code. Raises StockManagerFormatError via validate_workbook
    first if the workbook doesn't look right at all."""
    info = validate_workbook(path)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)  # merged-cell ranges need read_only=False
    ws = wb[info["stock_sheet"]]
    blocks = [
        ((1, 2, 3, 4, 5, 6), True),  # A-F: Product, Pack, Grade, Qty, Dispatch, Bal.Qty
        ((7, 8, 9, 10, 11, 12), True),  # G-L: same shape
        ((13, 14, 15, 16, 17), False),  # M-Q: Product, Size, Qty, Dispatch, Bal.Qty (no Grade)
    ]
    out: list[StockReportItem] = []
    for cols, has_grade in blocks:
        top_group: str | None = None
        sub_group: str | None = None
        last_code: Any = None
        for r in range(4, ws.max_row + 1):
            vals = [ws.cell(row=r, column=c).value for c in cols]
            if _is_header_row(vals):
                label = str(vals[0]).strip()
                if top_group is None:
                    top_group = label
                else:
                    sub_group = label
                last_code = None
                continue
            code = vals[0]
            if code is None:
                code = last_code  # forward-fill — same code, another pack/size row (STEP 1 finding #2)
            else:
                last_code = code
            if code is None or top_group is None:
                continue
            if has_grade:
                pack, grade, qty, dispatch, bal = vals[1], vals[2], vals[3], vals[4], vals[5]
                size = None
            else:
                size, qty, dispatch, bal = vals[1], vals[2], vals[3], vals[4]
                pack, grade = None, None
            if qty is None and dispatch is None and bal is None:
                continue  # a genuinely empty row, not a real item
            out.append(StockReportItem(
                top_group=top_group,
                sub_group=sub_group,
                code=str(code).strip(),
                pack=str(pack).strip() if pack else None,
                size=str(size).strip() if size else None,
                grade=str(grade).strip() if grade else None,
                opening_qty=_to_float(qty),
                dispatched_qty=_to_float(dispatch),
                current_qty=_to_float(bal),
            ))
    return out


def _parse_dispatch_date(raw: Any) -> str | None:
    """DD.MM.YYYY (dots) — confirmed, STEP 1 — distinct from the Stock
    sheet's own DD-MM-YYYY title convention. Returns None, never a
    guessed date, when the cell doesn't parse."""
    if raw is None:
        return None
    if hasattr(raw, "date"):  # openpyxl sometimes returns a real datetime
        try:
            return raw.date().isoformat()
        except AttributeError:
            return raw.isoformat()
    s = str(raw).strip()
    match = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$", s)
    if not match:
        return None
    dd, mm, yyyy = match.groups()
    try:
        return _date(int(yyyy), int(mm), int(dd)).isoformat()
    except ValueError:
        return None


def _split_multi_product(product_raw: str, qty_raw: str) -> tuple[list[DispatchLineItem], bool]:
    """STEP 1 finding #2 — ~13% of rows combine multiple products. Only
    splits on "&" (the SAME delimiter the Qty column also uses, giving a
    safe positional pairing); flags needs_review=True rather than
    guessing whenever the segment counts don't match or a residual "/"
    ambiguity remains in a product segment (e.g. "Omega 77/85" — which
    of the two does the paired qty actually belong to? — never guessed)."""
    if "&" not in product_raw and "/" not in product_raw:
        return [DispatchLineItem(product_text=product_raw.strip(), qty_text=qty_raw.strip())], False

    product_segments = [s.strip() for s in product_raw.split("&")]
    qty_segments = [s.strip() for s in qty_raw.split("&")] if "&" in qty_raw else [qty_raw.strip()]

    if len(product_segments) != len(qty_segments) or any("/" in seg for seg in product_segments):
        # Ambiguous — never guess a qty-to-product pairing. Return the
        # whole raw row as one unresolved line item for human review.
        return [DispatchLineItem(product_text=product_raw.strip(), qty_text=qty_raw.strip())], True

    return [DispatchLineItem(product_text=p, qty_text=q) for p, q in zip(product_segments, qty_segments)], False


def parse_dispatch_sheet(path: str) -> list[DispatchRow]:
    info = validate_workbook(path)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    ws = wb[info["dispatch_sheet"]]

    out: list[DispatchRow] = []
    for r in range(2, ws.max_row + 1):
        sl_no = ws.cell(row=r, column=1).value
        place = ws.cell(row=r, column=5).value
        if sl_no is None:
            if isinstance(place, str) and _MONTH_HEADER_RE.match(place.strip()):
                continue  # a real month-header row (STEP 1 finding #1) — not a dispatch
            if all(ws.cell(row=r, column=c).value is None for c in range(1, 13)):
                continue  # a genuinely blank row
            continue  # anything else blank-Sl.No. is not a real dispatch row either
        inv_date_raw = ws.cell(row=r, column=2).value
        inv_no = ws.cell(row=r, column=3).value
        customer = ws.cell(row=r, column=4).value
        product_raw = ws.cell(row=r, column=6).value
        qty_raw = ws.cell(row=r, column=7).value
        if inv_no is None or product_raw is None:
            continue
        inv_date_iso = _parse_dispatch_date(inv_date_raw)
        if inv_date_iso is None:
            continue  # no real date — never fabricate one
        line_items, needs_review = _split_multi_product(str(product_raw), str(qty_raw or ""))
        inv_no_str = str(inv_no).strip()
        out.append(DispatchRow(
            inv_date=inv_date_iso,
            inv_no=inv_no_str,
            customer=str(customer).strip() if customer else "",
            destination=str(place).strip() if place else None,
            product_raw=str(product_raw).strip(),
            qty_raw=str(qty_raw).strip() if qty_raw else "",
            line_items=line_items,
            needs_review=needs_review,
            transporter=(lambda v: str(v).strip() if v else None)(ws.cell(row=r, column=8).value),
            lr_no=(lambda v: str(v).strip() if v else None)(ws.cell(row=r, column=9).value),
            dkt_date=_parse_dispatch_date(ws.cell(row=r, column=10).value),
            delivery_date=_parse_dispatch_date(ws.cell(row=r, column=11).value),
            remarks=(lambda v: str(v).strip() if v else None)(ws.cell(row=r, column=12).value),
            tally_voucher_no=derive_tally_voucher_no(_date.fromisoformat(inv_date_iso), inv_no_str),
        ))
    return out
