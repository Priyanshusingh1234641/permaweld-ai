"""
Permaweld PDF Report Generator — Complete Version
Reports:
1. Full Business Report — Sales + Billing + Tender + Stock
2. Client Report — Full history for a specific client
3. Monthly Report — Summary for a specific month
4. Stock Report — Current stock status
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import re
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, HRFlowable, PageBreak)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
import pandas as pd

OUTPUT_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\outputs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Phase 68 production audit (S2) — generate_client_report()/
# generate_monthly_report() build a filename directly from a caller-
# supplied string (client_name / month, both reachable from an
# authenticated HTTP request path — fastapi_service/routers/reports.py's
# GET /client/{client_name}) with only a space->underscore replace, never
# a path-separator/traversal check. On Windows, os.path.join() silently
# DISCARDS its first argument if the second looks like an absolute path
# (e.g. "C:\\...") — so an unsanitized component could make the generated
# report write anywhere on disk, not merely escape OUTPUT_DIR. This strips
# anything other than alphanumerics/space/hyphen/underscore so the result
# can never contain a path separator, drive letter, or ".." segment.
def _safe_filename_component(value: str, max_length: int = 30) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _-]", "_", value or "")
    return cleaned.replace(" ", "_")[:max_length] or "unknown"


# Real bug fix, 2026-11-20 — every currency figure in this shared PDF
# base class used to be plain Western 3-digit comma grouping ("Rs
# 2,280,671") despite the "Rs" prefix implying Indian currency. Reuses
# the SAME shared Indian-grouping helper every other Indian-currency
# consumer in this app already uses, producing the real lakh/crore
# grouping ("Rs 22,80,671"). No literal ₹ symbol — reportlab's default
# Helvetica font has no glyph for U+20B9 and silently renders it as a
# black-square placeholder (confirmed by direct test).
def _inr(value) -> str:
    try:
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        return apply_indian_number_grouping(f"Rs {float(value):,.0f}")
    except (TypeError, ValueError):
        return "NOT AVAILABLE"

# ── Colors ────────────────────────────────────────────────────
DARK_GREEN  = colors.HexColor("#1B5E20")
MED_GREEN   = colors.HexColor("#2E7D32")
LIGHT_GREEN = colors.HexColor("#E8F5E9")
DARK_BLUE   = colors.HexColor("#1A237E")
RED         = colors.HexColor("#B71C1C")
LIGHT_RED   = colors.HexColor("#FFEBEE")
AMBER       = colors.HexColor("#E65100")
LIGHT_AMBER = colors.HexColor("#FFF8E1")
GRAY        = colors.HexColor("#F5F5F5")
DARK_GRAY   = colors.HexColor("#424242")
MED_GRAY    = colors.HexColor("#757575")
WHITE       = colors.white
BLACK       = colors.black


class PermaweldPDFGenerator:
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._setup_styles()

    def _setup_styles(self):
        self.title_style = ParagraphStyle("PWTitle",
            fontSize=22, textColor=WHITE, spaceAfter=2,
            alignment=TA_CENTER, fontName="Helvetica-Bold")
        self.subtitle_style = ParagraphStyle("PWSubtitle",
            fontSize=9, textColor=DARK_GRAY, spaceAfter=2,
            alignment=TA_CENTER)
        self.heading_style = ParagraphStyle("PWHeading",
            fontSize=13, textColor=DARK_GREEN, spaceBefore=10,
            spaceAfter=5, fontName="Helvetica-Bold")
        self.subheading_style = ParagraphStyle("PWSubHeading",
            fontSize=10, textColor=DARK_BLUE, spaceBefore=6,
            spaceAfter=3, fontName="Helvetica-Bold")
        self.normal_style = ParagraphStyle("PWNormal",
            fontSize=9, textColor=DARK_GRAY, spaceAfter=4)
        self.alert_style = ParagraphStyle("PWAlert",
            fontSize=9, textColor=RED, spaceAfter=4,
            fontName="Helvetica-Bold")
        self.footer_style = ParagraphStyle("PWFooter",
            fontSize=8, textColor=MED_GRAY, alignment=TA_CENTER)
        self.right_style = ParagraphStyle("PWRight",
            fontSize=8, textColor=MED_GRAY, alignment=TA_RIGHT)

    # ── Header ────────────────────────────────────────────────
    def _header(self, report_type, subtitle=""):
        elements = []

        LOGO_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\assets\permaweld_logo_pdf.png"

        # ── Banner with Logo ──────────────────────────────────
        try:
            from reportlab.platypus import Image as RLImage
            if os.path.exists(LOGO_PATH):
                logo = RLImage(LOGO_PATH, width=18*mm, height=18*mm)
            else:
                logo = Paragraph("🔧", ParagraphStyle("lg", fontSize=20, textColor=WHITE, alignment=TA_CENTER))
        except:
            logo = Paragraph("", ParagraphStyle("lg", fontSize=10, textColor=WHITE))

        title_para = Paragraph(
            "PERMAWELD PVT LTD",
            ParagraphStyle("PWTitle2", fontSize=20, textColor=WHITE,
                           fontName="Helvetica-Bold", alignment=TA_CENTER)
        )
        sub_para = Paragraph(
            f"Industrial Energy Solutions | 36+ Years of Excellence<br/><b>{report_type}</b>",
            ParagraphStyle("banner_sub", fontSize=9, textColor=LIGHT_GREEN,
                           alignment=TA_RIGHT)
        )

        banner_data = [[logo, title_para, sub_para]]
        banner = Table(banner_data, colWidths=[22*mm, 100*mm, 58*mm])
        banner.setStyle(TableStyle([
            ("BACKGROUND",   (0,0), (-1,-1), DARK_GREEN),
            ("ALIGN",        (0,0), (0,0),   "CENTER"),
            ("ALIGN",        (1,0), (1,0),   "CENTER"),
            ("ALIGN",        (2,0), (2,0),   "RIGHT"),
            ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
            ("TOPPADDING",   (0,0), (-1,-1), 10),
            ("BOTTOMPADDING",(0,0), (-1,-1), 10),
            ("LEFTPADDING",  (0,0), (0,0),   8),
            ("RIGHTPADDING", (2,0), (2,0),   8),
        ]))
        elements.append(banner)
        elements.append(Spacer(1, 6))

        # Date + subtitle
        date_str = datetime.now().strftime('%d %B %Y, %I:%M %p')
        elements.append(Paragraph(f"Generated: {date_str}", self.subtitle_style))
        if subtitle:
            elements.append(Paragraph(subtitle, self.subtitle_style))
        elements.append(Spacer(1, 8))
        return elements

    # ── Section Header ────────────────────────────────────────
    def _section_header(self, title, icon=""):
        elements = []
        header_data = [[Paragraph(f"{icon} {title}", ParagraphStyle(
            "sec_head", fontSize=11, textColor=WHITE,
            fontName="Helvetica-Bold", leftIndent=5))]]
        t = Table(header_data, colWidths=[180*mm])
        t.setStyle(TableStyle([
            ("BACKGROUND",   (0,0),(-1,-1), MED_GREEN),
            ("TOPPADDING",   (0,0),(-1,-1), 6),
            ("BOTTOMPADDING",(0,0),(-1,-1), 6),
        ]))
        elements.append(t)
        elements.append(Spacer(1, 4))
        return elements

    # ── Metrics Row ───────────────────────────────────────────
    def _metrics_table(self, metrics):
        data = []; row = []
        for i, (label, value, clr) in enumerate(metrics):
            val_para = Paragraph(f"<b>{value}</b>", ParagraphStyle(
                "mv", fontSize=13, textColor=clr,
                alignment=TA_CENTER, fontName="Helvetica-Bold"))
            lbl_para = Paragraph(label, ParagraphStyle(
                "ml", fontSize=8, textColor=MED_GRAY, alignment=TA_CENTER))
            cell = Table([[val_para],[lbl_para]], colWidths=[42*mm])
            cell.setStyle(TableStyle([
                ("BACKGROUND",   (0,0),(-1,-1), GRAY),
                ("BOX",          (0,0),(-1,-1), 0.5, colors.lightgrey),
                ("TOPPADDING",   (0,0),(-1,-1), 6),
                ("BOTTOMPADDING",(0,0),(-1,-1), 6),
            ]))
            row.append(cell)
            if len(row) == 4 or i == len(metrics)-1:
                while len(row) < 4: row.append("")
                data.append(row); row = []
        t = Table(data, colWidths=[45*mm]*4)
        t.setStyle(TableStyle([
            ("VALIGN", (0,0),(-1,-1),"MIDDLE"),
            ("ALIGN",  (0,0),(-1,-1),"CENTER"),
            ("PADDING",(0,0),(-1,-1), 4),
        ]))
        return t

    # ── Data Table ────────────────────────────────────────────
    def _data_table(self, df, col_widths=None, max_rows=50):
        if df is None or df.empty:
            return Paragraph("No data available", self.normal_style)
        df = df.head(max_rows)
        headers = [Paragraph(f"<b>{str(c).replace('_',' ').title()}</b>", ParagraphStyle(
            "th", fontSize=7, textColor=WHITE,
            alignment=TA_CENTER, fontName="Helvetica-Bold")) for c in df.columns]
        data = [headers]
        for ri, (_, row) in enumerate(df.iterrows()):
            data.append([Paragraph(str(v)[:35] if pd.notna(v) else "", ParagraphStyle(
                "td", fontSize=7, textColor=DARK_GRAY,
                alignment=TA_CENTER)) for v in row.values])
        n = len(df.columns)
        if not col_widths:
            col_widths = [180/n*mm]*n
        t = Table(data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), DARK_GREEN),
            ("ROWBACKGROUNDS",(0,1), (-1,-1),[WHITE, LIGHT_GREEN]),
            ("BOX",           (0,0), (-1,-1), 0.5, colors.lightgrey),
            ("INNERGRID",     (0,0), (-1,-1), 0.3, colors.lightgrey),
            ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
            ("TOPPADDING",    (0,0), (-1,-1), 3),
            ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ]))
        return t

    # ── Category Page Header (logo + company + category name) ─
    def _cat_header(self, cat_name, total=0, oos=0, low=0):
        elements = []
        LOGO_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\assets\permaweld_logo_pdf.png"
        CAT_COLORS = {
            "OMEGA":   colors.HexColor("#1B5E20"),
            "CTRL":    colors.HexColor("#1A237E"),
            "TLV":     colors.HexColor("#4A148C"),
            "MAGNA":   colors.HexColor("#B71C1C"),
            "ADDITIVE":colors.HexColor("#E65100"),
            "VELPLEX": colors.HexColor("#006064"),
        }
        cat_color = CAT_COLORS.get(str(cat_name).upper().strip(), DARK_GREEN)

        try:
            from reportlab.platypus import Image as RLImage
            logo = RLImage(LOGO_PATH, width=14*mm, height=14*mm) if os.path.exists(LOGO_PATH) else Paragraph("", ParagraphStyle("lg", fontSize=8, textColor=WHITE))
        except:
            logo = Paragraph("", ParagraphStyle("lg", fontSize=8, textColor=WHITE))

        co_para  = Paragraph("PERMAWELD PVT LTD",
            ParagraphStyle("co", fontSize=14, textColor=WHITE, fontName="Helvetica-Bold"))
        cat_para = Paragraph(f"{cat_name} — Stock Report | {datetime.now().strftime('%d %B %Y')}",
            ParagraphStyle("cp", fontSize=9, textColor=LIGHT_GREEN, alignment=TA_RIGHT))

        banner = Table([[logo, co_para, cat_para]], colWidths=[18*mm, 100*mm, 62*mm])
        banner.setStyle(TableStyle([
            ("BACKGROUND",   (0,0),(-1,-1), cat_color),
            ("VALIGN",       (0,0),(-1,-1), "MIDDLE"),
            ("TOPPADDING",   (0,0),(-1,-1), 8),
            ("BOTTOMPADDING",(0,0),(-1,-1), 8),
            ("LEFTPADDING",  (0,0),(0,0),   6),
            ("RIGHTPADDING", (-1,0),(-1,0), 8),
        ]))
        elements.append(banner)
        elements.append(Spacer(1, 6))
        elements.append(self._metrics_table([
            ("Total Products", str(total),                 DARK_BLUE),
            ("Out of Stock",   str(oos),                   RED),
            ("Low Stock",      str(low),                   AMBER),
            ("In Stock",       str(total - oos - low),     DARK_GREEN),
        ]))
        elements.append(Spacer(1, 8))
        return elements

    # ── Color-coded stock product table ───────────────────────
    def _stock_cat_table(self, df_cat, low_thresh=10):
        if df_cat is None or df_cat.empty:
            return Paragraph("No products.", self.normal_style)
        TH = ParagraphStyle("sth", fontSize=7, textColor=WHITE,
                             alignment=TA_CENTER, fontName="Helvetica-Bold")
        TD = ParagraphStyle("std", fontSize=7, textColor=DARK_GRAY, alignment=TA_CENTER)
        TDL= ParagraphStyle("stdl",fontSize=7, textColor=DARK_GRAY, alignment=TA_LEFT)

        headers = [
            Paragraph("<b>Product Name</b>", TH),
            Paragraph("<b>Pack</b>",         TH),
            Paragraph("<b>Grade</b>",        TH),
            Paragraph("<b>Stock In</b>",     TH),
            Paragraph("<b>Dispatched</b>",   TH),
            Paragraph("<b>Balance</b>",      TH),
            Paragraph("<b>Status</b>",       TH),
        ]
        data = [headers]
        row_bgs = []

        for ri, (_, row) in enumerate(df_cat.iterrows(), 1):
            bal   = float(row.get("current_stock", 0) or 0)
            qin   = float(row.get("qty_in",      0) or 0)
            disp  = float(row.get("dispatched",   0) or 0)
            prod  = str(row.get("product_name",  ""))[:45]
            pack  = str(row.get("pack",  "") or "")[:12]
            grade = str(row.get("grade", "") or "")[:12]

            if bal <= 0:
                bg, sc, st = LIGHT_RED,   RED,       "OUT OF STOCK"
            elif bal <= low_thresh:
                bg, sc, st = LIGHT_AMBER, AMBER,     f"LOW  ({bal:.0f})"
            else:
                bg, sc, st = WHITE,       DARK_GREEN, f"OK  ({bal:.0f})"

            row_bgs.append((ri, bg))
            data.append([
                Paragraph(prod,                    TDL),
                Paragraph(pack,                    TD),
                Paragraph(grade,                   TD),
                Paragraph(f"{qin:,.0f}",          TD),
                Paragraph(f"{disp:,.0f}",         TD),
                Paragraph(f"<b>{bal:,.1f}</b>",
                    ParagraphStyle("bal", fontSize=7, textColor=sc,
                                   alignment=TA_CENTER, fontName="Helvetica-Bold")),
                Paragraph(f"<b>{st}</b>",
                    ParagraphStyle("st", fontSize=7, textColor=sc,
                                   alignment=TA_CENTER, fontName="Helvetica-Bold")),
            ])

        col_w = [60*mm, 18*mm, 18*mm, 20*mm, 20*mm, 20*mm, 24*mm]
        style = [
            ("BACKGROUND",    (0,0),(-1,0), DARK_GREEN),
            ("BOX",           (0,0),(-1,-1), 0.5, colors.lightgrey),
            ("INNERGRID",     (0,0),(-1,-1), 0.3, colors.lightgrey),
            ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
            ("TOPPADDING",    (0,0),(-1,-1), 3),
            ("BOTTOMPADDING", (0,0),(-1,-1), 3),
            ("ALIGN",         (1,0),(-1,-1), "CENTER"),
        ]
        for ri, bg in row_bgs:
            style.append(("BACKGROUND", (0,ri),(-1,ri), bg))

        t = Table(data, colWidths=col_w, repeatRows=1)
        t.setStyle(TableStyle(style))
        return t

    # ── Footer ────────────────────────────────────────────────
    def _footer(self):
        elements = []
        elements.append(Spacer(1, 12))
        elements.append(HRFlowable(width="100%", thickness=1, color=DARK_GREEN))
        elements.append(Spacer(1, 4))
        footer_data = [[
            Paragraph("Permaweld Pvt Ltd", self.footer_style),
            Paragraph("Industrial Energy Solutions", self.footer_style),
            Paragraph(datetime.now().strftime('%d %B %Y'), self.footer_style),
        ]]
        ft = Table(footer_data, colWidths=[60*mm, 60*mm, 60*mm])
        ft.setStyle(TableStyle([("ALIGN",(0,0),(-1,-1),"CENTER")]))
        elements.append(ft)
        return elements

    # ════════════════════════════════════════════════════════
    # 1. FULL BUSINESS REPORT
    # ════════════════════════════════════════════════════════
    def generate_full_report(self):
        filename = f"Permaweld_Full_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=A4,
            leftMargin=15*mm, rightMargin=15*mm,
            topMargin=15*mm, bottomMargin=15*mm)
        elements = []
        elements += self._header("COMPLETE BUSINESS REPORT",
                                  f"Sales | Billing | Tender | Stock — FY {datetime.now().year}")

        # ── SALES ─────────────────────────────────────────────
        try:
            xl  = pd.ExcelFile(r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx")
            # Find latest sales sheet
            sales_sheet = None
            for s in xl.sheet_names:
                if 'sales' in s.lower() and '-' in s:
                    sales_sheet = s
            if not sales_sheet:
                sales_sheet = 'Sales 23-24'
            reg = xl.parse(sales_sheet, header=3)
            reg.columns = [str(c).strip() for c in reg.columns]
            reg.dropna(how="all", inplace=True)
            for c in reg.columns:
                cl = c.lower().strip()
                if cl == "client name":   reg.rename(columns={c:"client_name"}, inplace=True)
                elif cl == "consignee":   reg.rename(columns={c:"product"},     inplace=True)
                elif cl == "gross total": reg.rename(columns={c:"gross_total"},  inplace=True)
            if "client_name" in reg.columns:
                reg = reg[reg["client_name"].notna()]
                reg = reg[~reg["client_name"].astype(str).str.lower().str.strip().isin(
                    ["grand total","total","date","client name"])]
            if "gross_total" in reg.columns:
                reg["gross_total"] = pd.to_numeric(reg["gross_total"], errors="coerce").fillna(0)

            total_rev = reg["gross_total"].sum() if "gross_total" in reg.columns else 0
            total_cl  = reg["client_name"].nunique() if "client_name" in reg.columns else 0

            elements += self._section_header("SALES & OPERATIONS", "📦")
            elements.append(self._metrics_table([
                ("Total Revenue",  f"Rs {total_rev/100000:.1f}L", DARK_GREEN),
                ("Total Clients",  str(total_cl),                   DARK_BLUE),
                ("Transactions",   str(len(reg)),                   DARK_BLUE),
                ("Financial Year", "2023-24",                       MED_GREEN),
            ]))
            elements.append(Spacer(1, 6))

            if "client_name" in reg.columns and "gross_total" in reg.columns:
                top_cl = reg.groupby("client_name")["gross_total"].sum().nlargest(10).reset_index()
                top_cl.columns = ["Client", "Revenue (Rs)"]
                top_cl["Revenue (Rs)"] = top_cl["Revenue (Rs)"].apply(lambda x: _inr(x))
                elements.append(Paragraph("Top 10 Clients by Revenue", self.subheading_style))
                elements.append(self._data_table(top_cl, col_widths=[120*mm, 60*mm]))
                elements.append(Spacer(1, 4))

            # Monthly trend
            if "date" in reg.columns and "gross_total" in reg.columns:
                reg["date"] = pd.to_datetime(reg["date"], errors="coerce")
                reg["month"] = reg["date"].dt.strftime("%b-%Y")
                reg["month_num"] = reg["date"].dt.to_period("M")
                monthly = reg.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")
                monthly = monthly[["month","gross_total"]].rename(columns={"month":"Month","gross_total":"Revenue (Rs)"})
                monthly["Revenue (Rs)"] = monthly["Revenue (Rs)"].apply(lambda x: _inr(x))
                elements.append(Paragraph("Monthly Revenue Trend", self.subheading_style))
                elements.append(self._data_table(monthly, col_widths=[90*mm, 90*mm]))
        except Exception as e:
            elements.append(Paragraph(f"Sales data error: {e}", self.alert_style))

        # ── BILLING ───────────────────────────────────────────
        try:
            from agents.accounts_agent import _load_billing
            billing = _load_billing()

            elements.append(Spacer(1, 8))
            elements += self._section_header("BILLING & ACCOUNTS", "💳")

            if not billing.empty:
                total_inv = pd.to_numeric(billing.get("invoice_amount",     pd.Series()), errors="coerce").sum()
                total_rec = pd.to_numeric(billing.get("payment_received",   pd.Series()), errors="coerce").sum()
                total_out = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum()
                pending   = len(billing[billing["payment_status"].astype(str).str.lower().isin(["pending"])]) if "payment_status" in billing.columns else 0

                elements.append(self._metrics_table([
                    ("Total Invoiced", f"Rs {total_inv/100000:.1f}L", DARK_BLUE),
                    ("Collected",      f"Rs {total_rec/100000:.1f}L", DARK_GREEN),
                    ("Outstanding",    f"Rs {total_out/100000:.1f}L", RED),
                    ("Pending Inv.",   str(pending),                   AMBER),
                ]))
                elements.append(Spacer(1, 6))

                if "client_name" in billing.columns and "outstanding_amount" in billing.columns:
                    top_out = billing.groupby("client_name")["outstanding_amount"].sum().nlargest(10).reset_index()
                    top_out.columns = ["Client","Outstanding (Rs)"]
                    top_out["Outstanding (Rs)"] = top_out["Outstanding (Rs)"].apply(lambda x: _inr(x))
                    elements.append(Paragraph("Top Outstanding Clients", self.subheading_style))
                    elements.append(self._data_table(top_out, col_widths=[120*mm, 60*mm]))

                if "month" in billing.columns:
                    month_order = ["April","May","June","July","August","September","October","November","December","January","February","March"]
                    mdf = billing.groupby("month")["invoice_amount"].sum().reset_index()
                    mdf["month"] = pd.Categorical(mdf["month"], categories=month_order, ordered=True)
                    mdf = mdf.sort_values("month").dropna()
                    mdf.columns = ["Month","Billing (Rs)"]
                    mdf["Billing (Rs)"] = mdf["Billing (Rs)"].apply(lambda x: _inr(x))
                    elements.append(Spacer(1, 6))
                    elements.append(Paragraph("Month-wise Billing", self.subheading_style))
                    elements.append(self._data_table(mdf, col_widths=[90*mm, 90*mm]))
        except Exception as e:
            elements.append(Paragraph(f"Billing error: {e}", self.alert_style))

        # ── TENDER ────────────────────────────────────────────
        try:
            from utils.tender_loader import load_tender_data, get_tender_summary
            tender_data    = load_tender_data()
            tender_summary = get_tender_summary()

            elements.append(Spacer(1, 8))
            elements += self._section_header("TENDER MANAGEMENT", "📝")
            elements.append(self._metrics_table([
                ("Total Tenders", str(tender_summary['total_tenders']),              DARK_BLUE),
                ("Total Value",   f"Rs {tender_summary['total_value']/100000:.1f}L", DARK_BLUE),
                ("PO Received",   str(tender_summary['po_received']),                DARK_GREEN),
                ("Top Client",    str(tender_summary['top_client'])[:18],            MED_GREEN),
            ]))
            elements.append(Spacer(1, 6))

            pms = tender_data.get("pms", pd.DataFrame())
            if not pms.empty:
                show = [c for c in ["client_name","product","tender_value","po_status","po_number"] if c in pms.columns]
                elements.append(Paragraph("PMS Tenders", self.subheading_style))
                elements.append(self._data_table(pms[show].head(15) if show else pms.head(15)))

            ref = tender_data.get("refinery", pd.DataFrame())
            if not ref.empty:
                elements.append(Spacer(1, 4))
                show = [c for c in ["client_name","product","tender_value","po_status"] if c in ref.columns]
                elements.append(Paragraph("Refinery Tenders", self.subheading_style))
                elements.append(self._data_table(ref[show] if show else ref))
        except Exception as e:
            elements.append(Paragraph(f"Tender error: {e}", self.alert_style))

        # ── STOCK ─────────────────────────────────────────────
        try:
            from utils.stock_loader import get_stock_summary
            summ = get_stock_summary()

            elements.append(Spacer(1, 8))
            elements += self._section_header("STOCK & INVENTORY", "📦")
            _oos_raw = summ.get("out_of_stock", 0)
            _low_raw = summ.get("low_stock", 0)
            _oos_cnt = _oos_raw if isinstance(_oos_raw, int) else len(_oos_raw) if _oos_raw else 0
            _low_cnt = _low_raw if isinstance(_low_raw, int) else len(_low_raw) if _low_raw else 0
            elements.append(self._metrics_table([
                ("Total Products", str(summ.get("total_products",0)),  DARK_BLUE),
                ("Categories",     str(len(summ.get("categories",{}))),DARK_GREEN),
                ("Out of Stock",   str(_oos_cnt),                      RED),
                ("Low Stock",      str(_low_cnt),                      AMBER),
            ]))
            elements.append(Spacer(1, 6))

            # Category summary
            if summ.get("categories"):
                cat_data = [[
                    Paragraph("<b>Category</b>", ParagraphStyle("th",fontSize=8,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")),
                    Paragraph("<b>Products</b>", ParagraphStyle("th",fontSize=8,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")),
                    Paragraph("<b>Total Qty</b>",ParagraphStyle("th",fontSize=8,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")),
                    Paragraph("<b>Balance</b>",  ParagraphStyle("th",fontSize=8,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")),
                ]]
                for cat, info in summ["categories"].items():
                    cat_data.append([
                        Paragraph(cat, ParagraphStyle("td",fontSize=8,textColor=DARK_GRAY,alignment=TA_CENTER)),
                        Paragraph(str(info.get("total",0)),    ParagraphStyle("td",fontSize=8,textColor=DARK_GRAY,alignment=TA_CENTER)),
                        Paragraph(str(info.get("total_qty",0)),ParagraphStyle("td",fontSize=8,textColor=DARK_GRAY,alignment=TA_CENTER)),
                        Paragraph(str(info.get("total_bal",0)),ParagraphStyle("td",fontSize=8,textColor=DARK_GRAY,alignment=TA_CENTER)),
                    ])
                ct = Table(cat_data, colWidths=[55*mm,40*mm,40*mm,45*mm])
                ct.setStyle(TableStyle([
                    ("BACKGROUND",    (0,0),(-1,0), DARK_GREEN),
                    ("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,LIGHT_GREEN]),
                    ("BOX",           (0,0),(-1,-1),0.5,colors.lightgrey),
                    ("INNERGRID",     (0,0),(-1,-1),0.3,colors.lightgrey),
                    ("VALIGN",        (0,0),(-1,-1),"MIDDLE"),
                    ("TOPPADDING",    (0,0),(-1,-1),4),
                    ("BOTTOMPADDING", (0,0),(-1,-1),4),
                ]))
                elements.append(Paragraph("Category-wise Stock Summary", self.subheading_style))
                elements.append(ct)

            # OOS alerts
            if _oos_cnt > 0:
                elements.append(Spacer(1, 4))
                elements.append(Paragraph("Out of Stock Items:", self.subheading_style))
                if isinstance(_oos_raw, list):
                    for item in _oos_raw:
                        elements.append(Paragraph(
                            f"[OOS] {item.get('category','')} - {item.get('product','')}",
                            self.alert_style))
                else:
                    elements.append(Paragraph(
                        f"[OOS] {_oos_cnt} products out of stock. Open Stock tab for details.",
                        self.alert_style))
        except Exception as e:
            elements.append(Paragraph(f"Stock error: {e}", self.alert_style))

        elements += self._footer()
        doc.build(elements)
        return filepath

    # ════════════════════════════════════════════════════════
    # 2. CLIENT REPORT
    # ════════════════════════════════════════════════════════
    def generate_client_report(self, client_name=""):
        safe_client_name = _safe_filename_component(client_name)
        filename = f"Permaweld_Client_{safe_client_name}_{datetime.now().strftime('%Y%m%d')}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=A4,
            leftMargin=15*mm, rightMargin=15*mm,
            topMargin=15*mm, bottomMargin=15*mm)
        elements = []
        elements += self._header(f"CLIENT REPORT", client_name.upper())

        # ── Sales ─────────────────────────────────────────────
        try:
            xl  = pd.ExcelFile(r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx")
            # Find latest sales sheet
            sales_sheet = None
            for s in xl.sheet_names:
                if 'sales' in s.lower() and '-' in s:
                    sales_sheet = s
            if not sales_sheet:
                sales_sheet = 'Sales 23-24'
            reg = xl.parse(sales_sheet, header=3)
            reg.columns = [str(c).strip() for c in reg.columns]
            for c in reg.columns:
                cl = c.lower().strip()
                if cl == "client name":   reg.rename(columns={c:"client_name"}, inplace=True)
                elif cl == "consignee":   reg.rename(columns={c:"product"},     inplace=True)
                elif cl == "gross total": reg.rename(columns={c:"gross_total"},  inplace=True)
            reg.dropna(how="all", inplace=True)
            if "client_name" in reg.columns:
                reg = reg[reg["client_name"].notna()]
                client_sales = reg[reg["client_name"].astype(str).str.contains(client_name, case=False, na=False)]
            else:
                client_sales = pd.DataFrame()

            if not client_sales.empty:
                total_rev = pd.to_numeric(client_sales.get("gross_total", pd.Series()), errors="coerce").sum()
                elements += self._section_header("SALES HISTORY", "📦")
                elements.append(self._metrics_table([
                    ("Total Revenue",  _inr(total_rev),    DARK_GREEN),
                    ("Transactions",   str(len(client_sales)),     DARK_BLUE),
                    ("Products",       str(client_sales["product"].nunique() if "product" in client_sales.columns else 0), DARK_BLUE),
                    ("Period",         "2023-24",                  MED_GREEN),
                ]))
                elements.append(Spacer(1, 6))
                show = [c for c in ["date","product","narration","quantity","rate","gross_total"] if c in client_sales.columns]
                elements.append(self._data_table(client_sales[show].head(30) if show else client_sales.head(30)))
            else:
                elements.append(Paragraph(f"No sales records found for {client_name}", self.normal_style))
        except Exception as e:
            elements.append(Paragraph(f"Sales error: {e}", self.alert_style))

        # ── Billing ───────────────────────────────────────────
        try:
            from agents.accounts_agent import _load_billing
            billing = _load_billing()
            if not billing.empty and "client_name" in billing.columns:
                cb = billing[billing["client_name"].astype(str).str.contains(client_name, case=False, na=False)]
                if not cb.empty:
                    elements.append(Spacer(1, 8))
                    elements += self._section_header("BILLING & PAYMENT", "💳")
                    total_inv = pd.to_numeric(cb.get("invoice_amount",     pd.Series()), errors="coerce").sum()
                    total_rec = pd.to_numeric(cb.get("payment_received",   pd.Series()), errors="coerce").sum()
                    total_out = pd.to_numeric(cb.get("outstanding_amount", pd.Series()), errors="coerce").sum()
                    elements.append(self._metrics_table([
                        ("Total Invoiced", _inr(total_inv), DARK_BLUE),
                        ("Collected",      _inr(total_rec), DARK_GREEN),
                        ("Outstanding",    _inr(total_out), RED),
                        ("Invoices",       str(len(cb)),            DARK_BLUE),
                    ]))
                    elements.append(Spacer(1, 6))
                    show = [c for c in ["invoice_no","invoice_date","invoice_amount","payment_received","outstanding_amount","payment_status","month"] if c in cb.columns]
                    elements.append(self._data_table(cb[show].head(20) if show else cb.head(20)))
        except Exception as e:
            elements.append(Paragraph(f"Billing error: {e}", self.alert_style))

        # ── Tender ────────────────────────────────────────────
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            if frames:
                all_t = pd.concat(frames, ignore_index=True)
                if "client_name" in all_t.columns:
                    ct = all_t[all_t["client_name"].astype(str).str.contains(client_name, case=False, na=False)]
                    if not ct.empty:
                        elements.append(Spacer(1, 8))
                        elements += self._section_header("TENDER HISTORY", "📝")
                        tv = pd.to_numeric(ct.get("tender_value", pd.Series()), errors="coerce").sum()
                        po = len(ct[ct["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]) if "po_status" in ct.columns else 0
                        elements.append(self._metrics_table([
                            ("Total Tenders",  str(len(ct)),            DARK_BLUE),
                            ("Total Value",    _inr(tv),         DARK_BLUE),
                            ("PO Received",    str(po),                 DARK_GREEN),
                            ("PO Pending",     str(len(ct)-po),         AMBER),
                        ]))
                        elements.append(Spacer(1, 6))
                        show = [c for c in ["date","product","tender_value","po_status","po_number","sheet_name"] if c in ct.columns]
                        elements.append(self._data_table(ct[show].head(20) if show else ct.head(20)))
        except Exception as e:
            elements.append(Paragraph(f"Tender error: {e}", self.alert_style))

        elements += self._footer()
        doc.build(elements)
        return filepath

    # ════════════════════════════════════════════════════════
    # 3. MONTHLY REPORT
    # ════════════════════════════════════════════════════════
    def generate_monthly_report(self, month: str = "", year: int = None):
        if not year: year = datetime.now().year
        if not month: month = datetime.now().strftime("%B")

        safe_month = _safe_filename_component(str(month))
        safe_year = _safe_filename_component(str(year))
        filename = f"Permaweld_Monthly_{safe_month}_{safe_year}_{datetime.now().strftime('%Y%m%d')}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=A4,
            leftMargin=15*mm, rightMargin=15*mm,
            topMargin=15*mm, bottomMargin=15*mm)
        elements = []
        elements += self._header("MONTHLY REPORT", f"{month} {year}")

        # ── Monthly Sales ──────────────────────────────────────
        try:
            xl  = pd.ExcelFile(r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx")
            # Find latest sales sheet
            sales_sheet = None
            for s in xl.sheet_names:
                if 'sales' in s.lower() and '-' in s:
                    sales_sheet = s
            if not sales_sheet:
                sales_sheet = 'Sales 23-24'
            reg = xl.parse(sales_sheet, header=3)
            reg.columns = [str(c).strip() for c in reg.columns]
            for c in reg.columns:
                cl = c.lower().strip()
                if cl == "client name":   reg.rename(columns={c:"client_name"}, inplace=True)
                elif cl == "consignee":   reg.rename(columns={c:"product"},     inplace=True)
                elif cl == "gross total": reg.rename(columns={c:"gross_total"},  inplace=True)
            reg.dropna(how="all", inplace=True)
            if "date" in reg.columns:
                reg["date"] = pd.to_datetime(reg["date"], errors="coerce")
                reg["month_name"] = reg["date"].dt.strftime("%B")
                month_sales = reg[reg["month_name"].str.lower() == month.lower()]
            else:
                month_sales = pd.DataFrame()

            elements += self._section_header(f"SALES — {month.upper()} {year}", "📦")
            if not month_sales.empty:
                if "gross_total" in month_sales.columns:
                    month_sales["gross_total"] = pd.to_numeric(month_sales["gross_total"], errors="coerce").fillna(0)
                total_rev = month_sales["gross_total"].sum() if "gross_total" in month_sales.columns else 0
                elements.append(self._metrics_table([
                    ("Month Revenue",  _inr(total_rev), DARK_GREEN),
                    ("Transactions",   str(len(month_sales)),  DARK_BLUE),
                    ("Clients",        str(month_sales["client_name"].nunique() if "client_name" in month_sales.columns else 0), DARK_BLUE),
                    ("Month",          f"{month} {year}",      MED_GREEN),
                ]))
                elements.append(Spacer(1, 6))

                # Client wise
                if "client_name" in month_sales.columns and "gross_total" in month_sales.columns:
                    cl_wise = month_sales.groupby("client_name")["gross_total"].sum().reset_index().sort_values("gross_total", ascending=False)
                    cl_wise.columns = ["Client","Revenue (Rs)"]
                    cl_wise["Revenue (Rs)"] = cl_wise["Revenue (Rs)"].apply(lambda x: _inr(x))
                    elements.append(Paragraph("Client-wise Sales", self.subheading_style))
                    elements.append(self._data_table(cl_wise, col_widths=[120*mm, 60*mm]))
                    elements.append(Spacer(1, 4))

                show = [c for c in ["date","client_name","product","quantity","rate","gross_total"] if c in month_sales.columns]
                elements.append(Paragraph("All Transactions", self.subheading_style))
                elements.append(self._data_table(month_sales[show] if show else month_sales))
            else:
                elements.append(Paragraph(f"No sales data for {month} {year}", self.normal_style))
        except Exception as e:
            elements.append(Paragraph(f"Sales error: {e}", self.alert_style))

        # ── Monthly Billing ────────────────────────────────────
        try:
            from agents.accounts_agent import _load_billing
            billing = _load_billing()
            if not billing.empty and "month" in billing.columns:
                month_bill = billing[billing["month"].astype(str).str.lower() == month.lower()]
                elements.append(Spacer(1, 8))
                elements += self._section_header(f"BILLING — {month.upper()} {year}", "💳")
                if not month_bill.empty:
                    total_inv = pd.to_numeric(month_bill.get("invoice_amount",     pd.Series()), errors="coerce").sum()
                    total_rec = pd.to_numeric(month_bill.get("payment_received",   pd.Series()), errors="coerce").sum()
                    total_out = pd.to_numeric(month_bill.get("outstanding_amount", pd.Series()), errors="coerce").sum()
                    elements.append(self._metrics_table([
                        ("Billed",      _inr(total_inv), DARK_BLUE),
                        ("Collected",   _inr(total_rec), DARK_GREEN),
                        ("Outstanding", _inr(total_out), RED),
                        ("Invoices",    str(len(month_bill)),   DARK_BLUE),
                    ]))
                    elements.append(Spacer(1, 6))
                    show = [c for c in ["client_name","invoice_no","invoice_amount","payment_received","outstanding_amount","payment_status"] if c in month_bill.columns]
                    elements.append(self._data_table(month_bill[show] if show else month_bill))
                else:
                    elements.append(Paragraph(f"No billing data for {month}", self.normal_style))
        except Exception as e:
            elements.append(Paragraph(f"Billing error: {e}", self.alert_style))

        elements += self._footer()
        doc.build(elements)
        return filepath

    # ════════════════════════════════════════════════════════
    # 4. STOCK REPORT — Category-wise, with logo on every page
    # ════════════════════════════════════════════════════════
    def generate_stock_report(self):
        filename = f"Permaweld_Stock_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=A4,
            leftMargin=15*mm, rightMargin=15*mm,
            topMargin=15*mm, bottomMargin=15*mm)
        elements = []
        LOW_THRESH = 10

        # ── Load data ─────────────────────────────────────────
        df = pd.DataFrame()
        df_disp = pd.DataFrame()
        try:
            from utils.stock_loader import load_stock_data, get_dispatch_df
            df      = load_stock_data()
            df_disp = get_dispatch_df()
        except Exception as e:
            elements += self._header("STOCK REPORT", "Error")
            elements.append(Paragraph(f"Could not load stock data: {e}", self.alert_style))
            elements += self._footer()
            doc.build(elements)
            return filepath

        if df.empty:
            elements += self._header("STOCK REPORT", datetime.now().strftime("%d %B %Y"))
            elements.append(Paragraph("No stock data found. Add stock_data.xlsx to data/stock/.", self.normal_style))
            elements += self._footer()
            doc.build(elements)
            return filepath

        cs = pd.to_numeric(df["current_stock"], errors="coerce").fillna(0) if "current_stock" in df.columns else pd.Series(0, index=df.index)
        df = df.copy()
        df["_cs"] = cs
        oos_total = int((cs <= 0).sum())
        low_total = int(((cs > 0) & (cs <= LOW_THRESH)).sum())
        in_total  = int((cs > LOW_THRESH).sum())

        TH_S = ParagraphStyle("th8", fontSize=8, textColor=WHITE, alignment=TA_CENTER, fontName="Helvetica-Bold")
        TD_S = ParagraphStyle("td8", fontSize=8, textColor=DARK_GRAY, alignment=TA_CENTER)

        # ══════════════════════════════════════════════════════
        # PAGE 1 — Cover / Overall Summary
        # ══════════════════════════════════════════════════════
        elements += self._header("STOCK & INVENTORY REPORT", datetime.now().strftime("%d %B %Y"))
        elements += self._section_header("OVERALL STOCK SUMMARY")
        elements.append(self._metrics_table([
            ("Total Products", str(len(df)),    DARK_BLUE),
            ("Out of Stock",   str(oos_total),  RED),
            ("Low Stock",      str(low_total),  AMBER),
            ("In Stock",       str(in_total),   DARK_GREEN),
        ]))
        elements.append(Spacer(1, 10))

        # Category summary table
        if "category" in df.columns:
            elements += self._section_header("CATEGORY-WISE SUMMARY")
            elements.append(Spacer(1, 4))
            cat_rows = [[
                Paragraph("<b>Category</b>",       TH_S),
                Paragraph("<b>Total Products</b>", TH_S),
                Paragraph("<b>Out of Stock</b>",   TH_S),
                Paragraph("<b>Low Stock</b>",      TH_S),
                Paragraph("<b>In Stock</b>",       TH_S),
                Paragraph("<b>Total Balance</b>",  TH_S),
            ]]
            for cat, grp in df.groupby("category"):
                g_cs  = pd.to_numeric(grp["current_stock"], errors="coerce").fillna(0)
                g_oos = int((g_cs <= 0).sum())
                g_low = int(((g_cs > 0) & (g_cs <= LOW_THRESH)).sum())
                g_ok  = int((g_cs > LOW_THRESH).sum())
                g_bal = g_cs.sum()
                c_clr = RED if g_oos > 0 else (AMBER if g_low > 0 else DARK_GREEN)
                cat_rows.append([
                    Paragraph(f"<b>{cat}</b>", ParagraphStyle("cc", fontSize=8, textColor=c_clr, alignment=TA_CENTER, fontName="Helvetica-Bold")),
                    Paragraph(str(len(grp)),   TD_S),
                    Paragraph(f"<b>{g_oos}</b>" if g_oos else "0", ParagraphStyle("co", fontSize=8, textColor=RED if g_oos else DARK_GRAY, alignment=TA_CENTER, fontName="Helvetica-Bold" if g_oos else "Helvetica")),
                    Paragraph(f"<b>{g_low}</b>" if g_low else "0", ParagraphStyle("cl", fontSize=8, textColor=AMBER if g_low else DARK_GRAY, alignment=TA_CENTER, fontName="Helvetica-Bold" if g_low else "Helvetica")),
                    Paragraph(str(g_ok),       TD_S),
                    Paragraph(f"{g_bal:,.0f}", TD_S),
                ])
            ct = Table(cat_rows, colWidths=[35*mm, 30*mm, 30*mm, 28*mm, 27*mm, 30*mm])
            ct.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,0), DARK_GREEN),
                ("ROWBACKGROUNDS",(0,1),(-1,-1), [WHITE, LIGHT_GREEN]),
                ("BOX",           (0,0),(-1,-1), 0.5, colors.lightgrey),
                ("INNERGRID",     (0,0),(-1,-1), 0.3, colors.lightgrey),
                ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
                ("TOPPADDING",    (0,0),(-1,-1), 5),
                ("BOTTOMPADDING", (0,0),(-1,-1), 5),
            ]))
            elements.append(ct)

        elements += self._footer()

        # ══════════════════════════════════════════════════════
        # One page per category
        # ══════════════════════════════════════════════════════
        if "category" in df.columns:
            for cat, grp in df.groupby("category"):
                grp  = grp.copy()
                g_cs = pd.to_numeric(grp["current_stock"], errors="coerce").fillna(0)
                g_oos = int((g_cs <= 0).sum())
                g_low = int(((g_cs > 0) & (g_cs <= LOW_THRESH)).sum())

                elements.append(PageBreak())
                # Category header with logo + company name
                elements += self._cat_header(
                    cat_name=str(cat),
                    total=len(grp), oos=g_oos, low=g_low
                )

                # Full product table
                elements += self._section_header(f"{cat} — Complete Product List")
                elements.append(Spacer(1, 4))
                elements.append(self._stock_cat_table(grp, low_thresh=LOW_THRESH))
                elements.append(Spacer(1, 8))

                # OOS alert block
                oos_grp = grp[g_cs <= 0]
                if not oos_grp.empty:
                    elements += self._section_header(f"{cat} — OUT OF STOCK (Reorder Immediately)")
                    for _, r in oos_grp.iterrows():
                        pack = r.get("pack","") or r.get("grade","") or ""
                        elements.append(Paragraph(
                            f"[OOS]  {r.get('product_name','')}  {('| ' + pack) if pack else ''}",
                            self.alert_style))
                    elements.append(Spacer(1, 6))

                # Low stock warning block
                low_grp = grp[(g_cs > 0) & (g_cs <= LOW_THRESH)]
                if not low_grp.empty:
                    warn_style = ParagraphStyle("warn", fontSize=9, textColor=AMBER, spaceAfter=3, fontName="Helvetica-Bold")
                    elements += self._section_header(f"{cat} — LOW STOCK (Plan Reorder)")
                    for _, r in low_grp.iterrows():
                        bal  = float(r.get("current_stock", 0) or 0)
                        pack = r.get("pack","") or r.get("grade","") or ""
                        elements.append(Paragraph(
                            f"[LOW]  {r.get('product_name','')}  {('| ' + pack) if pack else ''}  |  Balance: {bal:.0f}",
                            warn_style))
                    elements.append(Spacer(1, 6))

                # Dispatch log for this category
                if not df_disp.empty and "product" in df_disp.columns:
                    cat_prods = set(grp["product_name"].str.strip().str.upper().tolist())
                    cat_disp  = df_disp[df_disp["product"].astype(str).str.strip().str.upper().isin(cat_prods)]
                    if not cat_disp.empty:
                        elements += self._section_header(f"{cat} — Recent Dispatches")
                        elements.append(Spacer(1, 4))
                        qty_c = "qty_display" if "qty_display" in cat_disp.columns else "qty"
                        show = [c for c in ["inv_date","customer","product", qty_c, "delivery_place","courier"] if c in cat_disp.columns]
                        elements.append(self._data_table(cat_disp[show].tail(20) if show else cat_disp.tail(20)))
                        elements.append(Spacer(1, 4))

                elements += self._footer()

        # ══════════════════════════════════════════════════════
        # Final page — Alert Summary (all OOS + Low)
        # ══════════════════════════════════════════════════════
        oos_df = df[cs <= 0]
        low_df = df[(cs > 0) & (cs <= LOW_THRESH)]

        if not oos_df.empty or not low_df.empty:
            elements.append(PageBreak())
            elements += self._header("STOCK ALERT SUMMARY",
                                      "Critical items requiring immediate attention")

            if not oos_df.empty:
                elements += self._section_header("OUT OF STOCK — Immediate Reorder Required")
                elements.append(Spacer(1, 4))
                elements.append(self._stock_cat_table(oos_df, low_thresh=LOW_THRESH))
                elements.append(Spacer(1, 10))

            if not low_df.empty:
                elements += self._section_header("LOW STOCK — Plan Reorder Soon")
                elements.append(Spacer(1, 4))
                elements.append(self._stock_cat_table(low_df, low_thresh=LOW_THRESH))

            elements += self._footer()

        # ══════════════════════════════════════════════════════
        # Dispatch Report — full log
        # ══════════════════════════════════════════════════════
        if not df_disp.empty:
            elements.append(PageBreak())
            elements += self._header("DISPATCH REPORT",
                                      f"Complete Dispatch Log | {datetime.now().strftime('%d %B %Y')}")

            # Summary KPIs
            total_disp_qty = pd.to_numeric(df_disp.get("qty", pd.Series()), errors="coerce").sum() if "qty" in df_disp.columns else 0
            unique_customers = df_disp["customer"].nunique() if "customer" in df_disp.columns else 0
            unique_products  = df_disp["product"].nunique()  if "product"  in df_disp.columns else 0

            elements += self._section_header("DISPATCH SUMMARY")
            elements.append(self._metrics_table([
                ("Total Dispatches",   str(len(df_disp)),         DARK_BLUE),
                ("Total Qty Shipped",  f"{total_disp_qty:,.0f}",  DARK_GREEN),
                ("Unique Customers",   str(unique_customers),     DARK_BLUE),
                ("Unique Products",    str(unique_products),      MED_GREEN),
            ]))
            elements.append(Spacer(1, 10))

            # Month-wise breakdown if date column exists
            date_col = next((c for c in ["inv_date","dkt_date","delivery_date"] if c in df_disp.columns), None)
            if date_col:
                df_disp["_parsed_date"] = pd.to_datetime(df_disp[date_col], errors="coerce", dayfirst=True)
                df_dated = df_disp.dropna(subset=["_parsed_date"])
                if not df_dated.empty:
                    df_dated = df_dated.copy()
                    df_dated["_month"] = df_dated["_parsed_date"].dt.strftime("%B %Y")
                    month_grp = df_dated.groupby("_month").agg(
                        Dispatches=("_month","count"),
                        Qty=("qty", lambda x: pd.to_numeric(x, errors="coerce").sum())
                    ).reset_index().rename(columns={"_month":"Month"})

                    elements += self._section_header("MONTH-WISE DISPATCH SUMMARY")
                    elements.append(Spacer(1, 4))

                    TH = ParagraphStyle("mth", fontSize=8, textColor=WHITE, alignment=TA_CENTER, fontName="Helvetica-Bold")
                    TD = ParagraphStyle("mtd", fontSize=8, textColor=DARK_GRAY, alignment=TA_CENTER)
                    mth_data = [[Paragraph("<b>Month</b>", TH), Paragraph("<b>Dispatches</b>", TH), Paragraph("<b>Total Qty</b>", TH)]]
                    for _, r in month_grp.iterrows():
                        mth_data.append([
                            Paragraph(str(r["Month"]),       TD),
                            Paragraph(str(int(r["Dispatches"])), TD),
                            Paragraph(f"{float(r['Qty']):,.0f}", TD),
                        ])
                    mt = Table(mth_data, colWidths=[70*mm, 55*mm, 55*mm])
                    mt.setStyle(TableStyle([
                        ("BACKGROUND",    (0,0),(-1,0), MED_GREEN),
                        ("ROWBACKGROUNDS",(0,1),(-1,-1), [WHITE, LIGHT_GREEN]),
                        ("BOX",           (0,0),(-1,-1), 0.5, colors.lightgrey),
                        ("INNERGRID",     (0,0),(-1,-1), 0.3, colors.lightgrey),
                        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
                        ("TOPPADDING",    (0,0),(-1,-1), 5),
                        ("BOTTOMPADDING", (0,0),(-1,-1), 5),
                    ]))
                    elements.append(mt)
                    elements.append(Spacer(1, 10))

            # Full dispatch table
            elements += self._section_header("COMPLETE DISPATCH LOG")
            elements.append(Spacer(1, 4))

            qty_col = "qty_display" if "qty_display" in df_disp.columns else "qty"
            show_cols = [c for c in ["sl_no","inv_date","inv_no","customer","delivery_place",
                                      "product", qty_col, "courier","dkt_no","dkt_date",
                                      "delivery_date","remarks"] if c in df_disp.columns]
            col_labels = {
                "sl_no":"#", "inv_date":"Inv Date", "inv_no":"Inv No",
                "customer":"Customer", "delivery_place":"Place",
                "product":"Product", "qty":"Qty", "qty_display":"Qty",
                "courier":"Courier", "dkt_no":"DKT No", "dkt_date":"DKT Date",
                "delivery_date":"Delivery Date", "remarks":"Remarks"
            }
            col_widths_map = {
                "sl_no":8*mm, "inv_date":18*mm, "inv_no":15*mm,
                "customer":38*mm, "delivery_place":20*mm,
                "product":22*mm, "qty":10*mm, "courier":15*mm,
                "dkt_no":20*mm, "dkt_date":16*mm,
                "delivery_date":18*mm, "remarks":15*mm
            }

            TH2 = ParagraphStyle("dth", fontSize=6, textColor=WHITE, alignment=TA_CENTER, fontName="Helvetica-Bold")
            TD2 = ParagraphStyle("dtd", fontSize=6, textColor=DARK_GRAY, alignment=TA_CENTER)
            TD2L= ParagraphStyle("dtdl",fontSize=6, textColor=DARK_GRAY, alignment=TA_LEFT)

            hdr_row = [Paragraph(f"<b>{col_labels.get(c,c)}</b>", TH2) for c in show_cols]
            disp_data = [hdr_row]
            for ri, (_, row) in enumerate(df_disp[show_cols].iterrows()):
                cells = []
                for c in show_cols:
                    v = str(row.get(c,"") or "")
                    if v in ["nan","None","NaT"]: v = ""
                    style = TD2L if c in ["customer","remarks"] else TD2
                    cells.append(Paragraph(v[:30], style))
                disp_data.append(cells)

            col_w = [col_widths_map.get(c, 15*mm) for c in show_cols]
            dt = Table(disp_data, colWidths=col_w, repeatRows=1)
            row_styles = [
                ("BACKGROUND",    (0,0),(-1,0), DARK_GREEN),
                ("BOX",           (0,0),(-1,-1), 0.5, colors.lightgrey),
                ("INNERGRID",     (0,0),(-1,-1), 0.3, colors.lightgrey),
                ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
                ("TOPPADDING",    (0,0),(-1,-1), 2),
                ("BOTTOMPADDING", (0,0),(-1,-1), 2),
                ("ALIGN",         (0,0),(-1,-1), "CENTER"),
            ]
            for ri in range(1, len(disp_data), 2):
                row_styles.append(("BACKGROUND", (0,ri),(-1,ri), LIGHT_GREEN))
            dt.setStyle(TableStyle(row_styles))
            elements.append(dt)
            elements += self._footer()

        doc.build(elements)
        return filepath

    # ════════════════════════════════════════════════════════
    # 5. STANDALONE DISPATCH REPORT
    # ════════════════════════════════════════════════════════
    def generate_dispatch_report(self):
        filename = f"Permaweld_Dispatch_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=A4,
            leftMargin=15*mm, rightMargin=15*mm,
            topMargin=15*mm, bottomMargin=15*mm)
        elements = []

        try:
            from utils.stock_loader import get_dispatch_df
            df_disp = get_dispatch_df()
        except Exception as e:
            elements += self._header("DISPATCH REPORT", "Error")
            elements.append(Paragraph(f"Could not load dispatch data: {e}", self.alert_style))
            elements += self._footer()
            doc.build(elements)
            return filepath

        elements += self._header("DISPATCH REPORT",
                                  f"Complete Delivery & Dispatch Log | {datetime.now().strftime('%d %B %Y')}")

        if df_disp.empty:
            elements.append(Paragraph("No dispatch records found.", self.normal_style))
            elements += self._footer()
            doc.build(elements)
            return filepath

        # ── KPI Metrics ───────────────────────────────────────
        qty_col = "qty_display" if "qty_display" in df_disp.columns else "qty"
        total_qty = pd.to_numeric(df_disp.get("qty", pd.Series()), errors="coerce").sum()
        customers = df_disp["customer"].nunique() if "customer" in df_disp.columns else 0
        products  = df_disp["product"].nunique()  if "product"  in df_disp.columns else 0

        elements += self._section_header("DISPATCH SUMMARY", "📦")
        elements.append(self._metrics_table([
            ("Total Dispatches",  str(len(df_disp)),        DARK_BLUE),
            ("Total Qty Shipped", f"{total_qty:,.0f} units", DARK_GREEN),
            ("Unique Customers",  str(customers),            DARK_BLUE),
            ("Unique Products",   str(products),             MED_GREEN),
        ]))
        elements.append(Spacer(1, 10))

        # ── Month-wise breakdown ──────────────────────────────
        date_col = next((c for c in ["inv_date","dkt_date","delivery_date"] if c in df_disp.columns), None)
        if date_col:
            df_disp["_dt"] = pd.to_datetime(df_disp[date_col], errors="coerce", dayfirst=True)
            df_dated = df_disp.dropna(subset=["_dt"]).copy()
            if not df_dated.empty:
                df_dated["_month"] = df_dated["_dt"].dt.strftime("%B %Y")
                month_grp = df_dated.groupby("_month").agg(
                    Dispatches=("_month","count"),
                    Qty=("qty", lambda x: pd.to_numeric(x, errors="coerce").sum())
                ).reset_index().rename(columns={"_month":"Month"})

                elements += self._section_header("MONTH-WISE DISPATCH SUMMARY", "📅")
                elements.append(Spacer(1, 4))
                TH = ParagraphStyle("mth",fontSize=8,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")
                TD = ParagraphStyle("mtd",fontSize=8,textColor=DARK_GRAY,alignment=TA_CENTER)
                mth_data = [[Paragraph("<b>Month</b>",TH), Paragraph("<b>No. of Dispatches</b>",TH), Paragraph("<b>Total Qty Shipped</b>",TH)]]
                for _, r in month_grp.iterrows():
                    mth_data.append([Paragraph(str(r["Month"]),TD), Paragraph(str(int(r["Dispatches"])),TD), Paragraph(f"{float(r['Qty']):,.0f}",TD)])
                mt = Table(mth_data, colWidths=[70*mm,55*mm,55*mm])
                mt.setStyle(TableStyle([
                    ("BACKGROUND",(0,0),(-1,0),MED_GREEN),("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,LIGHT_GREEN]),
                    ("BOX",(0,0),(-1,-1),0.5,colors.lightgrey),("INNERGRID",(0,0),(-1,-1),0.3,colors.lightgrey),
                    ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
                ]))
                elements.append(mt)
                elements.append(Spacer(1, 10))

        # ── Product-wise summary ──────────────────────────────
        if "product" in df_disp.columns:
            prod_grp = df_disp.groupby("product").agg(
                Dispatches=("product","count"),
                Qty=("qty", lambda x: pd.to_numeric(x, errors="coerce").sum())
            ).sort_values("Dispatches", ascending=False).reset_index()
            prod_grp.columns = ["Product","No. of Dispatches","Total Qty"]

            elements += self._section_header("PRODUCT-WISE DISPATCH SUMMARY", "📊")
            elements.append(Spacer(1, 4))
            elements.append(self._data_table(prod_grp, col_widths=[90*mm, 45*mm, 45*mm]))
            elements.append(Spacer(1, 10))

        # ── Full Dispatch Log ─────────────────────────────────
        elements.append(PageBreak())
        elements += self._header("COMPLETE DISPATCH LOG",
                                  f"All dispatch records | {datetime.now().strftime('%d %B %Y')}")
        elements += self._section_header("DETAILED DISPATCH LOG", "📋")
        elements.append(Spacer(1, 4))

        qty_c = "qty_display" if "qty_display" in df_disp.columns else "qty"
        show_cols = [c for c in ["sl_no","inv_date","inv_no","customer","delivery_place",
                                  "product", qty_c, "courier","dkt_no","remarks"] if c in df_disp.columns]
        col_labels = {
            "sl_no":"#","inv_date":"Inv Date","inv_no":"Inv No","customer":"Customer",
            "delivery_place":"Place","product":"Product","qty":"Qty","qty_display":"Qty",
            "courier":"Courier","dkt_no":"DKT No","remarks":"Remarks"
        }
        col_widths_map = {
            "sl_no":8*mm,"inv_date":18*mm,"inv_no":15*mm,"customer":40*mm,
            "delivery_place":20*mm,"product":25*mm,"qty":14*mm,"qty_display":14*mm,
            "courier":18*mm,"dkt_no":20*mm,"remarks":18*mm
        }

        TH2 = ParagraphStyle("dth",fontSize=6.5,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")
        TD2 = ParagraphStyle("dtd",fontSize=6.5,textColor=DARK_GRAY,alignment=TA_CENTER)
        TD2L= ParagraphStyle("dtdl",fontSize=6.5,textColor=DARK_GRAY,alignment=TA_LEFT)

        hdr  = [Paragraph(f"<b>{col_labels.get(c,c)}</b>", TH2) for c in show_cols]
        data = [hdr]
        for _, row in df_disp[show_cols].iterrows():
            cells = []
            for c in show_cols:
                v = str(row.get(c,"") or "")
                if v in ["nan","None","NaT"]: v = ""
                cells.append(Paragraph(v[:35], TD2L if c in ["customer","remarks"] else TD2))
            data.append(cells)

        col_w = [col_widths_map.get(c,15*mm) for c in show_cols]
        dt = Table(data, colWidths=col_w, repeatRows=1)
        row_styles = [
            ("BACKGROUND",(0,0),(-1,0),DARK_GREEN),("BOX",(0,0),(-1,-1),0.5,colors.lightgrey),
            ("INNERGRID",(0,0),(-1,-1),0.3,colors.lightgrey),("VALIGN",(0,0),(-1,-1),"MIDDLE"),
            ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
        ]
        for ri in range(1, len(data), 2):
            row_styles.append(("BACKGROUND",(0,ri),(-1,ri),LIGHT_GREEN))
        dt.setStyle(TableStyle(row_styles))
        elements.append(dt)
        elements += self._footer()

        doc.build(elements)
        return filepath

    # ════════════════════════════════════════════════════════
    # 6. BILLING REPORT — from stock_data.xlsx "Billing & Dispatch" sheet
    # ════════════════════════════════════════════════════════
    def generate_billing_report(self):
        filename = f"Permaweld_Billing_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=A4,
            leftMargin=15*mm, rightMargin=15*mm,
            topMargin=15*mm, bottomMargin=15*mm)
        elements = []

        # Load from stock_data.xlsx "Billing & Dispatch" sheet
        try:
            from utils.stock_loader import get_dispatch_df
            df = get_dispatch_df()
        except Exception as e:
            elements += self._header("BILLING REPORT", "Error")
            elements.append(Paragraph(f"Could not load Billing & Dispatch data: {e}", self.alert_style))
            elements += self._footer()
            doc.build(elements)
            return filepath

        elements += self._header("BILLING & DISPATCH INVOICE REPORT",
                                  f"Source: stock_data.xlsx | {datetime.now().strftime('%d %B %Y')}")

        if df.empty:
            elements.append(Paragraph("No billing data found in Billing & Dispatch sheet.", self.normal_style))
            elements += self._footer()
            doc.build(elements)
            return filepath

        # ── KPI Metrics ───────────────────────────────────────
        total_invoices = len(df)
        total_qty      = df["qty"].sum() if "qty" in df.columns else 0
        customers      = df["customer"].nunique() if "customer" in df.columns else 0
        products       = df["product"].nunique()  if "product"  in df.columns else 0

        elements += self._section_header("BILLING OVERVIEW", "💳")
        elements.append(self._metrics_table([
            ("Total Invoices",   str(total_invoices), DARK_BLUE),
            ("Total Qty Billed", f"{total_qty:,.0f}",  DARK_GREEN),
            ("Unique Customers", str(customers),       DARK_BLUE),
            ("Unique Products",  str(products),        MED_GREEN),
        ]))
        elements.append(Spacer(1, 10))

        # ── Month-wise summary ────────────────────────────────
        date_col = next((c for c in ["inv_date","dkt_date"] if c in df.columns), None)
        if date_col:
            df["_dt"] = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
            df_dated  = df.dropna(subset=["_dt"]).copy()
            if not df_dated.empty:
                df_dated["_month"] = df_dated["_dt"].dt.strftime("%B %Y")
                mgp = df_dated.groupby("_month").agg(
                    Invoices=("_month","count"),
                    Qty=("qty", lambda x: pd.to_numeric(x, errors="coerce").sum())
                ).reset_index().rename(columns={"_month":"Month"})

                elements += self._section_header("MONTH-WISE BILLING SUMMARY", "📅")
                elements.append(Spacer(1, 4))
                TH = ParagraphStyle("bth",fontSize=8,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")
                TD = ParagraphStyle("btd",fontSize=8,textColor=DARK_GRAY,alignment=TA_CENTER)
                mth_data = [[Paragraph("<b>Month</b>",TH), Paragraph("<b>No. of Invoices</b>",TH), Paragraph("<b>Total Qty Billed</b>",TH)]]
                for _, r in mgp.iterrows():
                    mth_data.append([Paragraph(str(r["Month"]),TD), Paragraph(str(int(r["Invoices"])),TD), Paragraph(f"{float(r['Qty']):,.0f}",TD)])
                mt = Table(mth_data, colWidths=[70*mm,55*mm,55*mm])
                mt.setStyle(TableStyle([
                    ("BACKGROUND",(0,0),(-1,0),MED_GREEN),("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,LIGHT_GREEN]),
                    ("BOX",(0,0),(-1,-1),0.5,colors.lightgrey),("INNERGRID",(0,0),(-1,-1),0.3,colors.lightgrey),
                    ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
                ]))
                elements.append(mt)
                elements.append(Spacer(1, 10))

        # ── Customer-wise summary ─────────────────────────────
        if "customer" in df.columns:
            cust_grp = df.groupby("customer").agg(
                Invoices=("customer","count"),
                Qty=("qty", lambda x: pd.to_numeric(x, errors="coerce").sum())
            ).sort_values("Invoices", ascending=False).reset_index()
            cust_grp.columns = ["Customer","No. of Invoices","Total Qty"]

            elements += self._section_header("CUSTOMER-WISE BILLING SUMMARY", "🏢")
            elements.append(Spacer(1, 4))
            elements.append(self._data_table(cust_grp, col_widths=[90*mm,45*mm,45*mm]))
            elements.append(Spacer(1, 10))

        # ── Product-wise summary ──────────────────────────────
        if "product" in df.columns:
            prod_grp = df.groupby("product").agg(
                Invoices=("product","count"),
                Qty=("qty", lambda x: pd.to_numeric(x, errors="coerce").sum())
            ).sort_values("Qty", ascending=False).reset_index()
            prod_grp.columns = ["Product","No. of Invoices","Total Qty Billed"]

            elements += self._section_header("PRODUCT-WISE BILLING SUMMARY", "📦")
            elements.append(Spacer(1, 4))
            elements.append(self._data_table(prod_grp, col_widths=[90*mm,45*mm,45*mm]))
            elements.append(Spacer(1, 10))

        # ── Complete Billing Log ──────────────────────────────
        elements.append(PageBreak())
        elements += self._header("COMPLETE BILLING REGISTER",
                                  f"All invoice entries | {datetime.now().strftime('%d %B %Y')}")
        elements += self._section_header("DETAILED INVOICE LOG", "📋")
        elements.append(Spacer(1, 4))

        qty_c    = "qty_display" if "qty_display" in df.columns else "qty"
        show     = [c for c in ["sl_no","inv_date","inv_no","customer","delivery_place",
                                  "product", qty_c, "courier","dkt_no","delivery_date","remarks"] if c in df.columns]
        col_lbl  = {
            "sl_no":"#","inv_date":"Inv Date","inv_no":"Inv No","customer":"Customer",
            "delivery_place":"Place","product":"Product","qty":"Qty","qty_display":"Qty",
            "courier":"Courier","dkt_no":"DKT No","delivery_date":"Delivery","remarks":"Remarks"
        }
        col_w_map = {
            "sl_no":7*mm,"inv_date":18*mm,"inv_no":15*mm,"customer":38*mm,
            "delivery_place":18*mm,"product":25*mm,"qty":12*mm,"qty_display":12*mm,
            "courier":16*mm,"dkt_no":18*mm,"delivery_date":16*mm,"remarks":15*mm
        }

        TH3 = ParagraphStyle("bth3",fontSize=6.5,textColor=WHITE,alignment=TA_CENTER,fontName="Helvetica-Bold")
        TD3 = ParagraphStyle("btd3",fontSize=6.5,textColor=DARK_GRAY,alignment=TA_CENTER)
        TD3L= ParagraphStyle("btd3l",fontSize=6.5,textColor=DARK_GRAY,alignment=TA_LEFT)

        hdr_row = [Paragraph(f"<b>{col_lbl.get(c,c)}</b>",TH3) for c in show]
        bdata   = [hdr_row]
        for _, row in df[show].iterrows():
            cells = []
            for c in show:
                v = str(row.get(c,"") or "")
                if v in ["nan","None","NaT"]: v = ""
                cells.append(Paragraph(v[:35], TD3L if c=="customer" else TD3))
            bdata.append(cells)

        col_w = [col_w_map.get(c,15*mm) for c in show]
        bt = Table(bdata, colWidths=col_w, repeatRows=1)
        row_styles_b = [
            ("BACKGROUND",(0,0),(-1,0),DARK_BLUE),("BOX",(0,0),(-1,-1),0.5,colors.lightgrey),
            ("INNERGRID",(0,0),(-1,-1),0.3,colors.lightgrey),("VALIGN",(0,0),(-1,-1),"MIDDLE"),
            ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
        ]
        for ri in range(1, len(bdata), 2):
            row_styles_b.append(("BACKGROUND",(0,ri),(-1,ri),colors.HexColor("#EEF2FF")))
        bt.setStyle(TableStyle(row_styles_b))
        elements.append(bt)
        elements += self._footer()

        doc.build(elements)
        return filepath


if __name__ == "__main__":
    gen = PermaweldPDFGenerator()
    print("Generating full report...")
    path = gen.generate_full_report()
    print(f"Done: {path}")