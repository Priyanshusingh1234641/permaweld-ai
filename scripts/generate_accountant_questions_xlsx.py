"""MASTER TASK v3, Item 4 — Accountant question sheet (prep only).

Regenerates reference/ACCOUNTANT_QUESTIONS.xlsx from the figures already
verified and recorded in reference/SPOT_CHECK_SHEET.md (data up to
09-Oct-2026, the real latest voucher across both configured Tally
companies as of that backup copy — never re-pulled live here, since the
task's own instruction pins this sheet to that exact date). Run directly:
    python scripts/generate_accountant_questions_xlsx.py
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "reference" / "ACCOUNTANT_QUESTIONS.xlsx"

COMPANY_NAME = "Permaweld Private Limited 2025-2026"
DATA_AS_OF = "09-Oct-2026"

HEADERS = ["#", "Question", "App value", "Tally report to open", "Accountant answer", "Confirmed? Y/N"]

ROWS = [
    (
        "Sundry Debtors shows ₹2.03 Cr from Tally's own Balance Sheet, but a "
        "ledger-by-ledger sum of all 70 Sundry Debtor ledgers totals ₹2,19,65,244.09 "
        "- a difference of about ₹16.85 lakh. Why does the ledger-wise sum not "
        "match the Balance Sheet group total? (Suspected cause: a chart-of-accounts "
        "sub-grouping/reorganization under Sundry Debtors - please confirm.)",
        "₹2,02,80,671.03 (Balance Sheet) vs ₹2,19,65,244.09 (ledger-wise sum, 70 ledgers)",
        "Balance Sheet > Sundry Debtors (drill down) and the Ledger Outstanding report",
    ),
    (
        "Bills Receivable (bill-wise outstanding) totals ₹2.00 Cr across 52 customers. "
        "Does this reconcile with the Balance Sheet Sundry Debtors figure (₹2.03 Cr) and "
        "the ledger-wise sum (₹2.19 Cr) above? Which of the three should the app treat as "
        "authoritative for client-wise ageing and collections?",
        "₹2,00,01,368.28 across 52 customers",
        "Bills Receivable report",
    ),
    (
        "Tally's own P&L shows FY2026-27 YTD (Apr - 9-Oct-2026) net profit as ₹2.55 Cr, but "
        "this uses an IDENTICAL opening/closing stock figure (₹1,81,79,262.38) regardless of "
        "the period-end date requested - meaning 7+ months of real stock movement (stock has "
        "fallen from about ₹1.81 Cr to ₹54.3 lakh per the Stock Summary report) is not "
        "reflected in this profit figure. Please confirm: (a) is this a pending year-end stock "
        "adjustment entry that has not been booked yet, and (b) what should the stock-adjusted "
        "profit figure be?",
        "Tally P&L net profit (unadjusted): ₹2,54,62,137.72. Stock drawn down over the period "
        "(Stock Summary, 31-Mar-2026 vs today): ₹1,26,95,734.74",
        "Profit & Loss A/c (period 1-Apr-2026 to 9-Oct-2026) and Stock Summary (31-Mar-2026 vs today)",
    ),
    (
        "Why does the Stock Summary report's closing stock value differ from the Balance "
        "Sheet's Closing Stock line by about ₹88.82 lakh as of 31-Mar-2025? (Possible cause: "
        "a manually-booked stock valuation vs partially-tracked stock items - please confirm.)",
        "Stock Summary: ₹23,83,388.38 vs Balance Sheet Closing Stock: ₹1,12,65,532.69 "
        "(difference ₹88,82,144.31)",
        "Stock Summary (as of 31-Mar-2025) and Balance Sheet (as of 31-Mar-2025)",
    ),
    (
        "Same question for 31-Mar-2026: the Stock Summary report's closing stock value differs "
        "from the Balance Sheet's Closing Stock line by about ₹49,833. Is this smaller gap the "
        "same root cause as 31-Mar-2025, or something else?",
        "Stock Summary: ₹1,81,29,429.20 vs Balance Sheet Closing Stock: ₹1,81,79,262.38 "
        "(difference ₹49,833.18)",
        "Stock Summary (as of 31-Mar-2026) and Balance Sheet (as of 31-Mar-2026)",
    ),
    (
        "For FY2025-26: which Purchase figure should the app treat as authoritative - the "
        "Purchase Register (voucher-level) or the P&L 'Purchase Accounts' (ledger-group) line? "
        "Neither matches exactly, and the Purchase Register's own gross vs GST-excl.-taxable "
        "figures are two different, both-real computations.",
        "Purchase Register gross: ₹5,25,62,314.62; Purchase Register taxable (GST-excl. "
        "approx.): ₹4,29,56,451.54; P&L 'Purchase Accounts' line: ₹5,28,57,253.22",
        "Purchase Register (FY2025-26) and Profit & Loss A/c > Purchase Accounts",
    ),
    (
        "Same question for FY2026-27 YTD (Apr - 9-Oct-2026): which Purchase figure is correct?",
        "Purchase Register gross: ₹1,74,52,738.94; Purchase Register taxable (GST-excl. "
        "approx.): ₹1,41,69,972.05; P&L 'Purchase Accounts' line: ₹1,80,16,815.99",
        "Purchase Register (FY2026-27 YTD) and Profit & Loss A/c > Purchase Accounts",
    ),
    (
        "These 8 items are service/labour charges currently grouped under the 'Primary' or "
        "'CTRL' stock groups instead of the dedicated 'Services' group, so the app's physical-"
        "stock logic currently counts them as physical stock (several show as negative stock "
        "as a result). Should these 8 be excluded from physical stock counts, stock value, and "
        "reorder logic app-wide? (If yes, the app will reclassify them as services only, same "
        "as the other 19 items already under the 'Services' group.)",
        "1) Carrying Out Inert Gases N2 & Hydrocarbon Leak Survey (Primary)\n"
        "2) Charges for Acoustic Survey of Control Valve (Primary)\n"
        "3) Charges for Carrying Out Thermography Service (CTRL)\n"
        "4) Charges for Condition Monitoring Service Using (CTRL)\n"
        "5) Charges for Mobilisation & Demo (Primary)\n"
        "6) Charges for Predictive Maintenance Services (CTRL)\n"
        "7) Maintenance and repair services (Primary)\n"
        "8) System Sustenance Audit (CTRL)",
        "Stock Item master - check each item's Parent group",
    ),
    (
        "Please confirm the FY Sales totals: Tally's P&L 'Sales Accounts' ledger-group total "
        "vs the app's GST-exclusive voucher-level sum differ by about ₹9.5 lakh for FY2025-26 "
        "and about ₹8.1 lakh for FY2026-27 YTD. Which should the app treat as authoritative?",
        "FY2024-25 (voucher, GST-excl.): ₹8,60,61,712.40\n"
        "FY2025-26 (voucher, GST-excl.): ₹8,89,80,250.14 vs P&L 'Sales Accounts': ₹8,80,28,460.29\n"
        "FY2026-27 YTD (voucher, GST-excl.): ₹5,87,21,920.19 vs P&L 'Sales Accounts': ₹5,79,10,712.99",
        "Sales Register (month-wise) and Profit & Loss A/c > Sales Accounts",
    ),
]


def _col_widths(ws, widths):
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width


def build_workbook() -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Accountant Questions"

    title_font = Font(size=14, bold=True)
    subtitle_font = Font(size=10, italic=True, color="555555")
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
    wrap = Alignment(wrap_text=True, vertical="top")
    wrap_center = Alignment(wrap_text=True, vertical="top", horizontal="center")

    ws.merge_cells("A1:F1")
    ws["A1"] = COMPANY_NAME
    ws["A1"].font = title_font
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.merge_cells("A2:F2")
    ws["A2"] = "Accountant Review Questions - data up to " + DATA_AS_OF
    ws["A2"].font = subtitle_font
    ws["A2"].alignment = Alignment(horizontal="center")

    header_row = 4
    for col, text in enumerate(HEADERS, start=1):
        cell = ws.cell(row=header_row, column=col, value=text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = wrap_center

    for i, (question, app_value, tally_report) in enumerate(ROWS, start=1):
        r = header_row + i
        ws.cell(row=r, column=1, value=i).alignment = wrap_center
        ws.cell(row=r, column=2, value=question).alignment = wrap
        ws.cell(row=r, column=3, value=app_value).alignment = wrap
        ws.cell(row=r, column=4, value=tally_report).alignment = wrap
        ws.cell(row=r, column=5, value="").alignment = wrap
        ws.cell(row=r, column=6, value="").alignment = wrap_center
        ws.row_dimensions[r].height = 90

    _col_widths(ws, [4, 46, 34, 28, 30, 14])
    ws.row_dimensions[header_row].height = 30
    ws.freeze_panes = "A5"

    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins = PageMargins(left=0.4, right=0.4, top=0.5, bottom=0.5, header=0.2, footer=0.2)
    ws.print_title_rows = f"{header_row}:{header_row}"

    return wb


def main() -> None:
    wb = build_workbook()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_PATH)
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
