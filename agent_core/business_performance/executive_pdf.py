"""Business Performance Intelligence — executive summary PDF, Phase 60 Section 8.

Subclasses the existing `utils.pdf_generator.PermaweldPDFGenerator` and
reuses its real header/section/metrics/table/footer primitives, exactly as
`agent_core/daily_reporting/pdf_report.py` (Phase 57) already established —
never a second, parallel PDF styling system. This module formats the dict
`fastapi_service.services.business_performance_service.get_overview()`
already produced — it never computes or invents a figure of its own.

Generate-and-return, matching every existing report endpoint in
`fastapi_service/routers/reports.py` (synchronous, no scheduler, no
delivery channel of its own) — Section 10's "do not introduce an
unnecessary scheduler" applies here.
"""
from __future__ import annotations

import io
from typing import Any

import pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from utils.pdf_generator import AMBER, DARK_BLUE, DARK_GREEN, MED_GRAY, MED_GREEN, RED, PermaweldPDFGenerator


def _fmt_inr(value: Any) -> str:
    """Real bug fix, 2026-11-20 — now reuses the SAME shared Indian-
    grouping helper every other Indian-currency consumer in this app
    uses, instead of plain Western 3-digit comma grouping. No literal
    ₹ symbol here either — reportlab's default Helvetica font has no
    glyph for it (confirmed by direct test: silently renders as a
    black-square placeholder)."""
    if value is None:
        return "NOT AVAILABLE"
    try:
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        return apply_indian_number_grouping(f"Rs {float(value):,.0f}")
    except (TypeError, ValueError):
        return "NOT AVAILABLE"


def _fmt_pct(value: Any) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):+.1f}%"
    except (TypeError, ValueError):
        return "N/A"


def _add_page_number(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MED_GRAY)
    canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


class ExecutiveSummaryPDF(PermaweldPDFGenerator):
    def generate_executive_summary(self, overview: dict[str, Any], generated_at_display: str) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
        )
        elements: list[Any] = []
        sales = overview.get("sales") or {}
        drivers = overview.get("drivers") or {}
        pipeline = overview.get("quotation_pipeline") or {}
        collection = overview.get("collection_status") or {}
        stock = overview.get("stock_position") or {}
        margin = overview.get("gross_margin") or {}

        # ── Executive Summary ────────────────────────────────
        elements += self._header("EXECUTIVE BUSINESS SUMMARY", f"Generated: {generated_at_display}")

        revenue_cmp = sales.get("revenue_comparison") or {}
        elements += self._section_header("EXECUTIVE SUMMARY", "\U0001F4CA")
        elements.append(self._metrics_table([
            ("Latest Period Revenue", _fmt_inr(revenue_cmp.get("latest_revenue")), DARK_BLUE),
            ("Previous Period Revenue", _fmt_inr(revenue_cmp.get("previous_revenue")), MED_GRAY),
            ("Revenue Change", _fmt_pct(revenue_cmp.get("change_pct")),
             DARK_GREEN if (revenue_cmp.get("change_pct") or 0) >= 0 else RED),
            ("Total Attributable Change", _fmt_inr(drivers.get("total_revenue_change")), AMBER),
        ]))
        elements.append(Spacer(1, 4))
        elements.append(self._metrics_table([
            ("Quotations Active", str(pipeline.get("total_active", "N/A")), DARK_BLUE),
            ("Awaiting Conversion", str(pipeline.get("accepted_awaiting_conversion", "N/A")), MED_GREEN),
            ("Converted", str(pipeline.get("converted", "N/A")), DARK_GREEN),
            ("Expired Unresolved", str(pipeline.get("expired_unresolved", "N/A")), RED),
        ]))
        elements.append(Spacer(1, 4))
        elements.append(self._metrics_table([
            ("Customers with Outstanding", str(collection.get("number_of_customers_with_outstanding", "N/A")), DARK_BLUE),
            ("Open Collection Tasks", str(collection.get("open_collection_tasks", "N/A")), AMBER),
            ("Stock Alerts", str(stock.get("alert_count", "N/A")), AMBER if stock.get("alert_count") else DARK_GREEN),
            ("Gross Margin", margin.get("display_value", "NOT AVAILABLE"),
             AMBER if margin.get("status") == "ESTIMATED" else RED),
        ]))
        elements.append(Spacer(1, 6))
        if margin.get("status") == "ESTIMATED":
            elements.append(Paragraph(
                "Gross margin is an ESTIMATED figure (fixed-percentage formula, not real cost/expense records) — "
                "not independently verifiable. Never treat as a confirmed profitability figure.",
                self.alert_style,
            ))
        elif margin.get("status") != "OBSERVED":
            elements.append(Paragraph("Gross margin: NOT AVAILABLE — no reliable cost data exists in this codebase.", self.alert_style))
        elements.append(PageBreak())

        # ── Sales Period Comparison ───────────────────────────
        elements += self._header("SALES PERFORMANCE", f"Generated: {generated_at_display}")
        elements += self._section_header("PERIOD-OVER-PERIOD COMPARISON", "\U0001F4C8")
        if sales.get("status") != "AVAILABLE":
            elements.append(Paragraph(f"Sales period comparison NOT AVAILABLE — {sales.get('reason', 'insufficient data')}.", self.alert_style))
        else:
            elements.append(Paragraph(
                f"{revenue_cmp.get('previous_period')} &rarr; {revenue_cmp.get('latest_period')}: "
                f"{_fmt_inr(revenue_cmp.get('previous_revenue'))} &rarr; {_fmt_inr(revenue_cmp.get('latest_revenue'))} "
                f"({_fmt_pct(revenue_cmp.get('change_pct'))})",
                self.normal_style,
            ))
            if revenue_cmp.get("caveat"):
                elements.append(Paragraph(revenue_cmp["caveat"], self.alert_style))
        elements.append(Spacer(1, 6))

        elements += self._section_header("WHAT'S DRIVING THE CHANGE", "\U0001F50D")
        if drivers.get("status") != "AVAILABLE":
            elements.append(Paragraph(f"Driver analysis NOT AVAILABLE — {drivers.get('reason', 'insufficient data')}.", self.alert_style))
        else:
            elements.append(Paragraph(drivers.get("correlation_disclaimer", ""), self.alert_style))
            elements.append(Spacer(1, 4))
            elements.append(Paragraph("Top Customer Contributors to the Change", self.subheading_style))
            cust_rows = drivers.get("top_customer_drivers") or []
            if cust_rows:
                cdf = pd.DataFrame(cust_rows)[["client", "revenue_previous_period", "revenue_latest_period", "change_amount"]]
                cdf.columns = ["Customer", "Previous", "Latest", "Change"]
                for col in ("Previous", "Latest", "Change"):
                    cdf[col] = cdf[col].apply(_fmt_inr)
                elements.append(self._data_table(cdf, col_widths=[70 * mm, 35 * mm, 35 * mm, 40 * mm], max_rows=10))
            else:
                elements.append(Paragraph("No customer-level change data available.", self.normal_style))
            elements.append(Spacer(1, 6))

            elements.append(Paragraph("Top Product Contributors to the Change", self.subheading_style))
            prod_rows = drivers.get("top_product_drivers") or []
            if prod_rows:
                pdf_df = pd.DataFrame(prod_rows)[["product", "revenue_previous_period", "revenue_latest_period", "change_amount", "trend"]]
                pdf_df.columns = ["Product", "Previous", "Latest", "Change", "Trend"]
                for col in ("Previous", "Latest", "Change"):
                    pdf_df[col] = pdf_df[col].apply(_fmt_inr)
                elements.append(self._data_table(pdf_df, col_widths=[55 * mm, 32 * mm, 32 * mm, 32 * mm, 29 * mm], max_rows=10))
            else:
                elements.append(Paragraph("No product-level change data available.", self.normal_style))
            elements.append(Spacer(1, 4))
            elements.append(Paragraph(drivers.get("evidence_note", ""), self.normal_style))

        elements.append(PageBreak())

        # ── Data Quality & Limitations ─────────────────────────
        elements += self._header("DATA QUALITY & LIMITATIONS", f"Generated: {generated_at_display}")
        elements += self._section_header("FRESHNESS", "\U0001F4C5")
        freshness = overview.get("freshness") or {}
        if freshness:
            fdf = pd.DataFrame([{"Source": k, "Status": v} for k, v in freshness.items()])
            elements.append(self._data_table(fdf, col_widths=[90 * mm, 90 * mm]))
        else:
            elements.append(Paragraph("Freshness information not available.", self.normal_style))
        elements.append(Spacer(1, 6))

        elements += self._section_header("LIMITATIONS", "⚠")
        for note in overview.get("limitations") or []:
            elements.append(Paragraph(f"&bull; {note}", self.alert_style))
            elements.append(Spacer(1, 2))

        elements += self._footer()

        doc.build(elements, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
        return buffer.getvalue()
