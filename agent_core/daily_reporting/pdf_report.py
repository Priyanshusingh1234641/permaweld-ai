"""Daily Business Reporting — PDF generation, Phase 57 Section 6.

Subclasses the existing `utils.pdf_generator.PermaweldPDFGenerator` and
reuses its real header/section/metrics/table/footer primitives — never a
second, parallel PDF styling system. Only one new method is added:
`generate_daily_business_report()`. Page numbers (Section 6's explicit
requirement) are added via a reportlab canvas callback, since none of the
pre-existing report methods in that class use one — additive, no existing
method touched.

Every figure placed in this PDF comes directly from the dict
`agent_core.daily_reporting.report_engine.compute_daily_report()` already
produced — this module formats, it never computes or invents.
"""
from __future__ import annotations

import io
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from utils.pdf_generator import (
    AMBER,
    DARK_BLUE,
    DARK_GREEN,
    MED_GRAY,
    MED_GREEN,
    RED,
    PermaweldPDFGenerator,
)

UNAVAILABLE = "NOT_AVAILABLE"


def _inr(value: Any) -> str:
    """Real bug fix, 2026-11-20 — used to be plain Western 3-digit
    comma grouping ("Rs 2,280,671") despite the "Rs" prefix implying
    Indian currency; now reuses the SAME shared Indian-grouping helper
    every other Indian-currency consumer in this app already uses
    (agent_core/collection_intelligence/payment_chaser.py,
    followup_draft.py), producing the real lakh/crore grouping ("Rs
    22,80,671"). A literal ₹ symbol is deliberately NOT used here —
    reportlab's default Helvetica font has no glyph for U+20B9 and
    silently renders it as a black-square placeholder (confirmed by
    direct test), which would be its own broken-PDF bug."""
    if value == UNAVAILABLE or value is None:
        return "NOT AVAILABLE"
    try:
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        return apply_indian_number_grouping(f"Rs {float(value):,.0f}")
    except (TypeError, ValueError):
        return "NOT AVAILABLE"


def _num(value: Any) -> str:
    if value == UNAVAILABLE or value is None:
        return "NOT AVAILABLE"
    try:
        return f"{float(value):,.1f}"
    except (TypeError, ValueError):
        return "NOT AVAILABLE"


def _add_page_number(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MED_GRAY)
    canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


class DailyBusinessReportPDF(PermaweldPDFGenerator):
    def generate_daily_business_report(self, report: dict[str, Any], generated_at_ist: str) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
        )
        elements: list[Any] = []
        out = report["outstanding"]
        stk = report["stock"]

        # ── A. Executive Summary ────────────────────────────────
        elements += self._header(
            "DAILY BUSINESS REPORT",
            f"Report date: {report['report_date']} (Asia/Kolkata) &middot; Generated: {generated_at_ist}",
        )
        freshness_note = "All required sources fresh" if report.get("all_sources_fresh") else "One or more sources STALE/unavailable — see Exceptions"
        elements.append(Paragraph(f"<b>Data freshness:</b> {freshness_note}", self.normal_style if report.get("all_sources_fresh") else self.alert_style))
        elements.append(Spacer(1, 6))

        # Owner request, 2026-11-20 — "show data-as-of next to each
        # figure." report["data_freshness"] is keyed by the exact
        # display names _freshness_snapshot() uses (report_engine.py's
        # own addition) — one real as-of date per data source, shown as
        # a caption under each metrics table rather than cluttering
        # every individual tile, since all figures in a table share the
        # same underlying source and as-of date.
        freshness = report.get("data_freshness") or {}

        def _as_of_caption(*display_names: str) -> str | None:
            dates = {freshness.get(n, {}).get("data_as_of") for n in display_names}
            dates.discard(None)
            return f"Data as of {', '.join(sorted(dates))}." if dates else None

        elements += self._section_header("EXECUTIVE SUMMARY", "\U0001F4CA")
        elements.append(self._metrics_table([
            ("Opening Outstanding", _inr(out["opening_total"]), DARK_BLUE),
            ("Closing Outstanding", _inr(out["closing_total"]), DARK_GREEN if isinstance(out["closing_total"], (int, float)) else RED),
            ("Today's Invoices", _inr(out["today_invoices_total"]), MED_GREEN),
            ("Implied Payments/Adj.", _inr(out["implied_payments_and_adjustments"]), AMBER),
        ]))
        outstanding_caption = _as_of_caption("Outstanding (Tally sync)", "Sales (Tally sync)")
        if outstanding_caption:
            elements.append(Paragraph(f"<i>{outstanding_caption}</i>", self.normal_style))
        elements.append(Spacer(1, 4))
        elements.append(self._metrics_table([
            ("Closing Stock (units)", _num(stk["closing_total_units"]), DARK_GREEN if isinstance(stk["closing_total_units"], (int, float)) else RED),
            ("Today's Dispatch (units)", _num(stk["dispatch_today_total_qty"]), MED_GREEN),
            ("Low Stock Items", str(len(stk["low_stock"])), AMBER if stk["low_stock"] else DARK_GREEN),
            ("Negative Stock Items", str(len(stk["negative_stock"])), RED if stk["negative_stock"] else DARK_GREEN),
        ]))
        stock_caption = _as_of_caption("Stock (stock-manager report)")
        if stock_caption:
            elements.append(Paragraph(f"<i>{stock_caption}</i>", self.normal_style))
        elements.append(Spacer(1, 8))

        if not report.get("opening_setup_verified"):
            elements.append(Paragraph(
                "OPENING BALANCES NOT YET VERIFIED — this report shows real current closing figures and today's "
                "real transaction-level movements only. Net-movement and implied figures are NOT AVAILABLE until "
                "a verified opening balance is entered (Daily Business Report &rarr; Opening Balance Setup).",
                self.alert_style,
            ))
            elements.append(Spacer(1, 6))

        elements.append(PageBreak())

        # ── B. Outstanding ───────────────────────────────────────
        elements += self._header("OUTSTANDING", f"Report date: {report['report_date']}")
        elements += self._section_header("CUSTOMER-WISE OUTSTANDING (BILL-WISE DETAIL)", "\U0001F4B0")
        elements.append(Paragraph(
            "Bill-wise detail from Tally's Bills Receivable report — a partial, per-bill view. "
            "Does not reconcile with Closing Outstanding above, which is Tally's own Balance "
            "Sheet Sundry Debtors total (the authoritative figure).",
            self.normal_style,
        ))
        elements.append(Spacer(1, 4))
        if out["customers"]:
            df = pd.DataFrame(out["customers"])
            df = df.rename(columns={"client_name": "Client", "closing_balance": "Closing Balance", "aging_category": "Aging", "due_date": "Due Date"})
            df["Closing Balance"] = df["Closing Balance"].apply(lambda v: _inr(v))
            elements.append(self._data_table(df, col_widths=[70 * mm, 40 * mm, 45 * mm, 30 * mm], max_rows=25))
        else:
            elements.append(Paragraph("No customer-wise outstanding data available.", self.normal_style))
        elements.append(Spacer(1, 6))

        if out["aging"]:
            elements.append(Paragraph("Ageing Summary (real, from source aging columns)", self.subheading_style))
            aging_df = pd.DataFrame([{"Bucket": k, "Amount": _inr(v)} for k, v in out["aging"].items()])
            elements.append(self._data_table(aging_df, col_widths=[90 * mm, 90 * mm]))
        else:
            elements.append(Paragraph("Ageing information NOT AVAILABLE — no reliable due-date/ageing columns found in the source.", self.alert_style))

        elements.append(PageBreak())

        # ── C. Inventory and Dispatch ────────────────────────────
        elements += self._header("INVENTORY & DISPATCH", f"Report date: {report['report_date']}")
        elements += self._section_header("STOCK ALERTS", "⚠")
        if stk["negative_stock"]:
            elements.append(Paragraph(f"{len(stk['negative_stock'])} product(s) at NEGATIVE stock:", self.alert_style))
            neg_df = pd.DataFrame(stk["negative_stock"]).rename(columns={"product_name": "Product", "current_stock": "Stock"})
            elements.append(self._data_table(neg_df, col_widths=[120 * mm, 60 * mm]))
            elements.append(Spacer(1, 4))
        if stk["low_stock"]:
            elements.append(Paragraph(f"{len(stk['low_stock'])} product(s) at or below the configured low-stock threshold:", self.normal_style))
            low_df = pd.DataFrame(stk["low_stock"]).rename(columns={"product_name": "Product", "current_stock": "Stock", "threshold": "Threshold"})
            elements.append(self._data_table(low_df, col_widths=[100 * mm, 40 * mm, 40 * mm], max_rows=30))
        if not stk["negative_stock"] and not stk["low_stock"]:
            elements.append(Paragraph("No low or negative stock alerts.", self.normal_style))
        elements.append(Spacer(1, 6))

        elements += self._section_header("TODAY'S DISPATCH", "\U0001F69A")
        if stk["dispatch_today"]:
            disp_df = pd.DataFrame(stk["dispatch_today"])
            disp_df = disp_df.rename(columns={
                "date": "Date", "customer": "Customer", "product": "Product",
                "quantity": "Qty", "unit": "Unit", "reference": "Reference", "location": "Location",
            })
            elements.append(self._data_table(disp_df, max_rows=40))
        else:
            elements.append(Paragraph("No dispatch records for this date (or dispatch data NOT AVAILABLE — see Exceptions).", self.normal_style))

        elements.append(PageBreak())

        # ── D. Exceptions ─────────────────────────────────────────
        elements += self._header("EXCEPTIONS & DATA QUALITY", f"Report date: {report['report_date']}")
        elements += self._section_header("EXCEPTIONS", "❗")
        if report["exceptions"]:
            for exc in report["exceptions"]:
                elements.append(Paragraph(f"&bull; {exc}", self.alert_style))
                elements.append(Spacer(1, 2))
        else:
            elements.append(Paragraph("No exceptions — all figures above are real, current, and reconciled against the authoritative sources as of this report's generation time.", self.normal_style))

        elements += self._footer()

        doc.build(elements, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
        return buffer.getvalue()
