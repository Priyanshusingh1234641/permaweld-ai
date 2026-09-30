"""
Permaweld Client Visit Tracker & Quotation Generator
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
import os
from datetime import datetime, timedelta
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

VISIT_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\visits\client_visits.xlsx"
QUOTE_DIR  = r"C:\Users\rajpu\Desktop\permaweld_ai\outputs\quotations"

os.makedirs(os.path.dirname(VISIT_FILE), exist_ok=True)
os.makedirs(QUOTE_DIR, exist_ok=True)


# ════════════════════════════════════════════════════════════
# CLIENT VISIT TRACKER
# ════════════════════════════════════════════════════════════

def save_visit(data: dict) -> bool:
    """Save client visit to Excel"""
    try:
        columns = ["Visit Date","Client Name","Location","Purpose",
                   "Contact Person","Discussion","Outcome",
                   "Next Follow-up Date","Next Action","Salesperson",
                   "Entry Date"]

        if os.path.exists(VISIT_FILE):
            wb = openpyxl.load_workbook(VISIT_FILE)
            ws = wb.active
        else:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Visits"
            # Header
            hfill = PatternFill("solid", fgColor="1B5E20")
            hfont = Font(color="FFFFFF", bold=True)
            for ci, col in enumerate(columns, 1):
                cell = ws.cell(row=1, column=ci, value=col)
                cell.fill = hfill
                cell.font = hfont
                cell.alignment = Alignment(horizontal="center")

        next_row = ws.max_row + 1
        if next_row == 2 and ws.cell(1,1).value is None:
            next_row = 2

        for ci, col in enumerate(columns, 1):
            ws.cell(row=next_row, column=ci, value=data.get(col, ""))

        # Column widths
        col_widths = [14,30,20,18,20,35,25,18,25,15,18]
        for i, w in enumerate(col_widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

        wb.save(VISIT_FILE)
        return True
    except Exception as e:
        print(f"Visit save error: {e}")
        return False


def load_visits() -> pd.DataFrame:
    """Load all visits"""
    try:
        if not os.path.exists(VISIT_FILE):
            return pd.DataFrame()
        df = pd.read_excel(VISIT_FILE)
        df = df.dropna(how="all")
        if "Visit Date" in df.columns:
            df["Visit Date"] = pd.to_datetime(df["Visit Date"], errors="coerce")
        if "Next Follow-up Date" in df.columns:
            df["Next Follow-up Date"] = pd.to_datetime(df["Next Follow-up Date"], errors="coerce")
        return df
    except Exception as e:
        print(f"Visit load error: {e}")
        return pd.DataFrame()


def get_followups_due(days: int = 7) -> pd.DataFrame:
    """Get visits where follow-up is due in next N days"""
    df = load_visits()
    if df.empty or "Next Follow-up Date" not in df.columns:
        return pd.DataFrame()
    today    = pd.Timestamp.today().normalize()
    due_date = today + pd.Timedelta(days=days)
    return df[
        (df["Next Follow-up Date"] >= today) &
        (df["Next Follow-up Date"] <= due_date)
    ].sort_values("Next Follow-up Date")


def get_overdue_followups() -> pd.DataFrame:
    """Get overdue follow-ups"""
    df = load_visits()
    if df.empty or "Next Follow-up Date" not in df.columns:
        return pd.DataFrame()
    today = pd.Timestamp.today().normalize()
    return df[df["Next Follow-up Date"] < today].sort_values("Next Follow-up Date")


# ════════════════════════════════════════════════════════════
# QUOTATION GENERATOR
# ════════════════════════════════════════════════════════════

QUOTE_TERMS = [
    "Payment: 30 days from date of invoice",
    "Delivery: 2-3 weeks from order confirmation",
    "Prices are exclusive of GST (18%)",
    "This quotation is valid for 30 days",
    "Freight charges extra at actuals",
]


def generate_quotation(data: dict) -> str:
    """
    Generate professional quotation Excel file
    data = {
        client_name, client_address, client_contact,
        quote_no, quote_date, valid_till,
        items: [{product, description, qty, unit, rate, gst_pct}],
        terms, notes, prepared_by
    }
    Returns: filepath
    """
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import numbers

    quote_no = data.get("quote_no", f"PW/Q/{datetime.now().strftime('%Y%m%d%H%M')}")
    fname    = f"Quotation_{quote_no.replace('/','_')}_{data.get('client_name','')[:20].replace(' ','_')}.xlsx"
    filepath = os.path.join(QUOTE_DIR, fname)

    wb  = openpyxl.Workbook()
    ws  = wb.active
    ws.title = "Quotation"

    # Styles
    DARK_GREEN  = "1B5E20"
    MED_GREEN   = "2E7D32"
    LIGHT_GREEN = "E8F5E9"
    AMBER       = "FFF8E1"

    def hdr(cell, text, bg=DARK_GREEN, size=11, bold=True, align="center", color="FFFFFF"):
        cell.value     = text
        cell.font      = Font(bold=bold, size=size, color=color)
        cell.fill      = PatternFill("solid", fgColor=bg)
        cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)

    def val(cell, text, bold=False, size=10, align="left", color="000000"):
        cell.value     = text
        cell.font      = Font(bold=bold, size=size, color=color)
        cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)

    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"),  bottom=Side(style="thin")
    )

    # Column widths
    col_ws = [5,30,35,10,8,14,10,16]
    for i, w in enumerate(col_ws, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # ── Row 1: Company Header ────────────────────────────────
    ws.merge_cells("A1:H1")
    ws["A1"] = "PERMAWELD PVT LTD"
    ws["A1"].font      = Font(bold=True, size=18, color="FFFFFF")
    ws["A1"].fill      = PatternFill("solid", fgColor=DARK_GREEN)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 35

    ws.merge_cells("A2:H2")
    ws["A2"] = "Industrial Energy Solutions | 36+ Years of Excellence | info@permaweld.com"
    ws["A2"].font      = Font(size=9, color="FFFFFF")
    ws["A2"].fill      = PatternFill("solid", fgColor=MED_GREEN)
    ws["A2"].alignment = Alignment(horizontal="center")
    ws.row_dimensions[2].height = 18

    # ── Row 3: Quotation Title ───────────────────────────────
    ws.merge_cells("A3:H3")
    ws["A3"] = "QUOTATION"
    ws["A3"].font      = Font(bold=True, size=14, color=DARK_GREEN)
    ws["A3"].alignment = Alignment(horizontal="center")
    ws.row_dimensions[3].height = 25

    # ── Rows 4-7: Quote Info ─────────────────────────────────
    ws.row_dimensions[4].height = 20
    ws.row_dimensions[5].height = 20
    ws.row_dimensions[6].height = 20
    ws.row_dimensions[7].height = 20

    # Left — Client info
    ws.merge_cells("A4:D4"); val(ws["A4"], "To:", bold=True, color=DARK_GREEN)
    ws.merge_cells("A5:D5"); val(ws["A5"], data.get("client_name",""), bold=True, size=11)
    ws.merge_cells("A6:D6"); val(ws["A6"], data.get("client_address",""))
    ws.merge_cells("A7:D7"); val(ws["A7"], f"Attn: {data.get('client_contact','')}")

    # Right — Quote details
    ws.merge_cells("E4:F4"); val(ws["E4"], "Quotation No:", bold=True)
    ws.merge_cells("G4:H4"); val(ws["G4"], quote_no, bold=True, color=DARK_GREEN)
    ws.merge_cells("E5:F5"); val(ws["E5"], "Date:", bold=True)
    ws.merge_cells("G5:H5"); val(ws["G5"], str(data.get("quote_date", datetime.now().strftime("%d-%b-%Y"))))
    ws.merge_cells("E6:F6"); val(ws["E6"], "Valid Till:", bold=True)
    ws.merge_cells("G6:H6"); val(ws["G6"], str(data.get("valid_till", "")), color="C62828", bold=True)
    ws.merge_cells("E7:F7"); val(ws["E7"], "Ref:", bold=True)
    ws.merge_cells("G7:H7"); val(ws["G7"], data.get("reference",""))

    # ── Row 8: Blank ─────────────────────────────────────────
    ws.row_dimensions[8].height = 8

    # ── Row 9: Subject ───────────────────────────────────────
    ws.merge_cells("A9:H9")
    ws["A9"] = f"Subject: {data.get('subject', 'Quotation for Supply of Products')}"
    ws["A9"].font      = Font(bold=True, size=10)
    ws["A9"].fill      = PatternFill("solid", fgColor=LIGHT_GREEN)
    ws["A9"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[9].height = 20

    # ── Row 10: Table Header ──────────────────────────────────
    ws.row_dimensions[10].height = 25
    headers = ["Sr.","Product / Description","Details","Qty","Unit","Rate (Rs)","GST%","Amount (Rs)"]
    for ci, h in enumerate(headers, 1):
        hdr(ws.cell(10, ci), h)

    # ── Items ─────────────────────────────────────────────────
    items    = data.get("items", [])
    start_row= 11
    subtotal = 0
    total_gst= 0

    for ri, item in enumerate(items, start_row):
        ws.row_dimensions[ri].height = 22
        qty   = float(item.get("qty",   1))
        rate  = float(item.get("rate",  0))
        gst   = float(item.get("gst_pct", 18))
        amount= qty * rate
        gst_amt = amount * gst / 100
        subtotal += amount
        total_gst+= gst_amt

        row_fill = PatternFill("solid", fgColor=LIGHT_GREEN if ri%2==0 else "FFFFFF")

        vals = [ri-start_row+1, item.get("product",""), item.get("description",""),
                qty, item.get("unit","Nos"), rate, f"{gst:.0f}%", amount]
        for ci, v in enumerate(vals, 1):
            cell = ws.cell(ri, ci, v)
            cell.border    = thin
            cell.fill      = row_fill
            cell.alignment = Alignment(horizontal="center" if ci in [1,4,5,7] else "left",
                                        vertical="center")
            cell.font = Font(size=10)
            if ci in [6,8]:
                cell.number_format = '#,##0.00'
                cell.alignment = Alignment(horizontal="right")

    # ── Totals ────────────────────────────────────────────────
    total_row  = start_row + len(items)
    grand_total= subtotal + total_gst

    ws.row_dimensions[total_row].height   = 22
    ws.row_dimensions[total_row+1].height = 22
    ws.row_dimensions[total_row+2].height = 25

    # Subtotal
    ws.merge_cells(f"A{total_row}:G{total_row}")
    val(ws[f"A{total_row}"], "Sub Total (excl. GST):", bold=True, align="right")
    ws[f"H{total_row}"] = subtotal
    ws[f"H{total_row}"].number_format = '#,##0.00'
    ws[f"H{total_row}"].font = Font(bold=True)
    ws[f"H{total_row}"].alignment = Alignment(horizontal="right")

    # GST
    ws.merge_cells(f"A{total_row+1}:G{total_row+1}")
    val(ws[f"A{total_row+1}"], "GST Amount:", bold=True, align="right")
    ws[f"H{total_row+1}"] = total_gst
    ws[f"H{total_row+1}"].number_format = '#,##0.00'
    ws[f"H{total_row+1}"].font = Font(bold=True)
    ws[f"H{total_row+1}"].alignment = Alignment(horizontal="right")

    # Grand Total
    ws.merge_cells(f"A{total_row+2}:G{total_row+2}")
    ws[f"A{total_row+2}"] = "GRAND TOTAL (incl. GST):"
    ws[f"A{total_row+2}"].font = Font(bold=True, size=11, color="FFFFFF")
    ws[f"A{total_row+2}"].fill = PatternFill("solid", fgColor=DARK_GREEN)
    ws[f"A{total_row+2}"].alignment = Alignment(horizontal="right", vertical="center")

    ws[f"H{total_row+2}"] = grand_total
    ws[f"H{total_row+2}"].number_format = '#,##0.00'
    ws[f"H{total_row+2}"].font = Font(bold=True, size=11, color="FFFFFF")
    ws[f"H{total_row+2}"].fill = PatternFill("solid", fgColor=DARK_GREEN)
    ws[f"H{total_row+2}"].alignment = Alignment(horizontal="right", vertical="center")

    # ── Terms ─────────────────────────────────────────────────
    terms_start = total_row + 4
    ws.merge_cells(f"A{terms_start}:H{terms_start}")
    ws[f"A{terms_start}"] = "Terms & Conditions:"
    ws[f"A{terms_start}"].font = Font(bold=True, size=10, color=DARK_GREEN)
    ws[f"A{terms_start}"].fill = PatternFill("solid", fgColor=LIGHT_GREEN)

    terms = data.get("terms", QUOTE_TERMS)
    for i, term in enumerate(terms, terms_start+1):
        ws.merge_cells(f"A{i}:H{i}")
        ws[f"A{i}"] = f"• {term}"
        ws[f"A{i}"].font = Font(size=9)

    # Notes
    notes_row = terms_start + len(terms) + 2
    if data.get("notes"):
        ws.merge_cells(f"A{notes_row}:H{notes_row}")
        ws[f"A{notes_row}"] = f"Note: {data['notes']}"
        ws[f"A{notes_row}"].font = Font(size=9, italic=True)
        notes_row += 1

    # Signature
    sign_row = notes_row + 2
    ws.merge_cells(f"A{sign_row}:D{sign_row}")
    val(ws[f"A{sign_row}"], "For PERMAWELD PVT LTD", bold=True)
    ws.merge_cells(f"F{sign_row}:H{sign_row}")
    val(ws[f"F{sign_row}"], "Accepted By (Client)", bold=True)

    ws.merge_cells(f"A{sign_row+3}:D{sign_row+3}")
    val(ws[f"A{sign_row+3}"], f"Authorised Signatory", bold=True)
    if data.get("prepared_by"):
        ws.merge_cells(f"A{sign_row+4}:D{sign_row+4}")
        val(ws[f"A{sign_row+4}"], f"Prepared by: {data['prepared_by']}")

    wb.save(filepath)
    print(f"Quotation saved: {filepath}")
    return filepath


if __name__ == "__main__":
    # Test quotation
    test = {
        "client_name":    "KARNATAKA POWER CORPORATION LTD",
        "client_address": "Bangalore, Karnataka",
        "client_contact": "Mr. Kumar",
        "quote_no":       "PW/Q/2025/001",
        "quote_date":     datetime.now().strftime("%d-%b-%Y"),
        "valid_till":     (datetime.now() + timedelta(days=30)).strftime("%d-%b-%Y"),
        "subject":        "Supply of OMEGA Greases and TLV Products",
        "prepared_by":    "Demo Person 02",
        "items": [
            {"product":"OMEGA 85","description":"High Performance Grease 5 KG","qty":10,"unit":"KG","rate":1200,"gst_pct":18},
            {"product":"OMEGA 77","description":"Industrial Grease 5 KG","qty":5,"unit":"KG","rate":950,"gst_pct":18},
            {"product":"TLV Steam Trap","description":"JA3-16 15mm Steam Trap","qty":2,"unit":"Nos","rate":8500,"gst_pct":18},
        ],
    }
    path = generate_quotation(test)
    print(f"Test quotation: {path}")