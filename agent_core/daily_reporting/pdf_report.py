"""Daily Business Reporting — PDF generation.

Redesigned 2026-11-25 (owner request): the previous layout mixed two
different data sources into invented "Opening/Closing/Implied Payments"
figures, showed a fabricated zero for today's dispatch (a dead legacy
Excel source — see agent_core.daily_reporting.report_engine_v2's own
docstring for the investigation), used developer-facing text
("NOT_AVAILABLE"), hard-truncated customer/product names to 35
characters, and forced a PageBreak() between every section regardless of
how much content that section actually had.

Reads EXCLUSIVELY from report["v2"] (agent_core.daily_reporting.
report_engine_v2.compute_report_v2()'s output) — never the legacy
top-level report["outstanding"]/report["stock"] keys, which still exist
on the same persisted record only because the on-screen Daily Report
page (next-app) and its own tests still read them; this file no longer
does.

Subclasses utils.pdf_generator.PermaweldPDFGenerator and reuses its
header/section-header/footer primitives, but defines its own table/tile
builders: the shared _data_table() truncates every cell to 35 characters
(exactly the "truncated names" complaint), and _metrics_table() only
lays out in rows of 4 (the new design needs 6 headline tiles — 3x2 with
no empty cells, not 4+2 with two blank cells).

No PageBreak() is ever inserted between sections here — content flows
naturally, and every table that can legitimately be long (ageing,
overdue, critical/watch stock) uses repeatRows=1 so a real multi-page
table repeats its header cleanly instead of being awkwardly split.
"""
from __future__ import annotations

import io
from datetime import date as date_cls
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.pdf_generator import (
    AMBER,
    DARK_BLUE,
    DARK_GRAY,
    DARK_GREEN,
    LIGHT_GREEN,
    MED_GRAY,
    MED_GREEN,
    RED,
    WHITE,
    PermaweldPDFGenerator,
)

NOT_AVAILABLE = "NOT_AVAILABLE"


def _pretty_date(value: str | None) -> str | None:
    """'2026-10-09' or a full ISO timestamp -> '9 Oct 2026' — never the
    raw ISO form in reader-facing text."""
    if not value:
        return None
    try:
        d = date_cls.fromisoformat(str(value)[:10])
    except ValueError:
        return None
    return f"{d.day} {d.strftime('%b %Y')}"


def _inr(value: Any) -> str:
    if value == NOT_AVAILABLE or value is None:
        return "Not available"
    try:
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        return apply_indian_number_grouping(f"Rs {float(value):,.0f}")
    except (TypeError, ValueError):
        return "Not available"


def _inr_paise(value: Any) -> str:
    """To the paise. Used only where the reader is being asked to
    RECONCILE two figures (the outstanding and payables difference
    lines): a claim that A - B = C has to be checkable against Tally,
    and three independently rounded rupees need not add up. Every
    headline tile and table stays on _inr()'s whole rupees."""
    if value == NOT_AVAILABLE or value is None:
        return "Not available"
    try:
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        return apply_indian_number_grouping(f"Rs {float(value):,.2f}")
    except (TypeError, ValueError):
        return "Not available"


def _amount_or_na(value: Any, as_of: str | None) -> str:
    """Sentence-case, human-dated unavailability — never '0' and never
    the developer word NOT_AVAILABLE (owner's explicit Section B.2)."""
    if value == NOT_AVAILABLE or value is None:
        pretty = _pretty_date(as_of)
        return f"Not available (Tally data up to {pretty})" if pretty else "Not available"
    return _inr(value)



def _vs_last_month(h: dict[str, Any]) -> str:
    """The "vs same days last month" half of headline tile 1, with the
    real delta and percentage. Owner request, 2026-12-13: the tile
    already showed both figures side by side and left the reader to do
    the subtraction. Returns "" when last month's figure is unavailable
    -- never a fabricated 0% against an unknown base."""
    last = (h.get("sales_same_days_last_month") or {}).get("total")
    this = (h.get("sales_month_to_date") or {}).get("total")
    if last == NOT_AVAILABLE or last is None:
        return ""
    out = f"<br/>vs {_inr(last)}"
    if this == NOT_AVAILABLE or this is None or not last:
        return out
    delta = this - last
    pct = (delta / abs(last)) * 100
    colour = "#2E7D32" if delta >= 0 else "#C62828"
    return out + f' <font color="{colour}">({"+" if delta >= 0 else ""}{pct:.0f}%)</font>'

def _count_or_na(value: Any) -> str:
    if value == NOT_AVAILABLE or value is None:
        return "Not available"
    return str(value)


def _days_or_na(value: Any) -> str:
    if value is None or value == NOT_AVAILABLE:
        return "Not available"
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return "Not available"


def _add_page_number(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MED_GRAY)
    canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


_TH_STYLE = ParagraphStyle("v2th", fontSize=7.5, textColor=WHITE, alignment=TA_CENTER, fontName="Helvetica-Bold", leading=9)
_TD_STYLE = ParagraphStyle("v2td", fontSize=7.5, textColor=DARK_GRAY, alignment=TA_CENTER, leading=9)
_TD_LEFT_STYLE = ParagraphStyle("v2tdl", fontSize=7.5, textColor=DARK_GRAY, alignment=TA_LEFT, leading=9)


class DailyBusinessReportPDF(PermaweldPDFGenerator):
    # ── Shared building blocks ──────────────────────────────────

    def _headline_tiles(self, tiles: list[tuple[str, str, Any]]) -> Table:
        """A 3-wide grid (2 rows for the 6 headline tiles) — never 4+2
        with two blank cells, unlike the shared _metrics_table()."""
        cols = 3
        rows: list[list[Any]] = []
        row: list[Any] = []
        for label, value, clr in tiles:
            val_para = Paragraph(f"<b>{value}</b>", ParagraphStyle("tv", fontSize=12, textColor=clr, alignment=TA_CENTER, fontName="Helvetica-Bold", leading=14))
            lbl_para = Paragraph(label, ParagraphStyle("tl", fontSize=8, textColor=MED_GRAY, alignment=TA_CENTER))
            cell = Table([[val_para], [lbl_para]], colWidths=[58 * mm])
            cell.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F5F5F5")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.lightgrey),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            row.append(cell)
            if len(row) == cols:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        t = Table(rows, colWidths=[60 * mm] * cols)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("PADDING", (0, 0), (-1, -1), 3)]))
        return t

    def _wrap_table(self, headers: list[str], rows: list[list[str]], col_widths: list[float], left_align_cols: set[int] | None = None, repeat_header: bool = True) -> Table:
        """Word-wraps every cell to its column width instead of hard-
        truncating text (the shared _data_table()'s own 35-character
        cut, which is exactly the "truncated names" complaint). Suitable
        for a genuinely long table — repeat_header=True re-prints the
        header row on every page it spans."""
        left_align_cols = left_align_cols or set()
        data: list[list[Any]] = [[Paragraph(f"<b>{h}</b>", _TH_STYLE) for h in headers]]
        for row in rows:
            data.append([Paragraph(str(v) if v not in (None, "") else "&mdash;", _TD_LEFT_STYLE if i in left_align_cols else _TD_STYLE) for i, v in enumerate(row)])
        t = Table(data, colWidths=col_widths, repeatRows=1 if repeat_header else 0)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), DARK_GREEN),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GREEN]),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    def _no_data_line(self, text: str) -> Paragraph:
        return Paragraph(text, self.normal_style)

    def _stale_banner(self, freshness: dict[str, Any]) -> Table:
        """The red stale-data banner (owner requirement, 2026-12-08).

        Sits above every figure in the report. The 2026-11-26 edition
        led with a confident headline and disclosed 52-day-old sales
        data only in a footnote, which is the wrong way round: a figure
        Sir cannot trust should be flagged before he reads it, not
        after he has acted on it.

        Deliberately a filled red block rather than red text — this has
        to survive being printed, forwarded and read on a phone."""
        title = Paragraph(
            f"<b>&#9888;&nbsp; {freshness.get('banner_title', 'STALE DATA')}</b>",
            ParagraphStyle("stale_t", fontSize=11, textColor=WHITE, alignment=TA_LEFT, fontName="Helvetica-Bold", leading=14),
        )
        body_style = ParagraphStyle("stale_b", fontSize=8.5, textColor=WHITE, alignment=TA_LEFT, leading=11)
        rows: list[list[Any]] = [[title]]
        for line in freshness.get("banner_lines", []):
            rows.append([Paragraph(f"&bull; {line}", body_style)])
        rows.append([Paragraph(
            "Figures below are the latest on file, not today's. Treat them as out of date until the sync catches up.",
            ParagraphStyle("stale_f", fontSize=8, textColor=WHITE, alignment=TA_LEFT, leading=10),
        )])
        t = Table(rows, colWidths=[180 * mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), RED),
            ("BOX", (0, 0), (-1, -1), 1.0, RED),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    # ── Main entry point ────────────────────────────────────────

    def generate_daily_business_report(
        self, report: dict[str, Any], generated_at_ist: str, include_annex: bool = False
    ) -> bytes:
        """`include_annex` defaults to False (owner requirement,
        2026-12-08: "Target 2 pages max for Sir. Full stock list can be
        an optional annex, off by default"). Every existing caller keeps
        working unchanged and now gets the short report."""
        v2 = report["v2"]
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            # Tightened 2026-12-08 for the two-page target. The page
            # number sits at 10mm, so a 14mm bottom margin still clears
            # it; nothing is clipped.
            leftMargin=13 * mm, rightMargin=13 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
        )
        elements: list[Any] = []

        elements += self._header(
            "DAILY BUSINESS REPORT",
            f"Report date: {v2['report_date']} (Asia/Kolkata) &middot; Generated: {generated_at_ist}",
        )

        # ── STALE DATA BANNER ────────────────────────────────────
        # Owner requirement, 2026-12-08. The 2026-11-26 report led with a
        # confident headline and mentioned 52-day-old sales data only in
        # a note further down. Anything not current now says so here,
        # above every figure, before Sir reads a single number.
        fresh = v2.get("data_freshness") or {}
        if fresh.get("is_stale"):
            elements.append(self._stale_banner(fresh))
            elements.append(Spacer(1, 5))

        # ── Headline ─────────────────────────────────────────────
        h = v2["headline"]
        pay = v2.get("payables") or {}
        pnl = v2.get("pnl") or {}
        tiles = [
            ("Sales this month (vs same days last month)", f"{_amount_or_na(h['sales_month_to_date']['total'], h['sales_month_to_date']['data_as_of'])}" + _vs_last_month(h), DARK_GREEN),
            ("Sales FY to date (vs last FY same period)", f"{_amount_or_na(h['sales_fy_to_date']['total'], h['sales_fy_to_date']['data_as_of'])}" + (f"<br/>vs {_inr(h['sales_last_fy_same_period']['total'])}" if h["sales_last_fy_same_period"]["total"] != NOT_AVAILABLE else ""), DARK_GREEN),
            ("Outstanding total", _amount_or_na(h["outstanding_total"], h["outstanding_data_as_of"]), DARK_BLUE if h["outstanding_total"] != NOT_AVAILABLE else RED),
            ("Overdue &gt; 90 days", _amount_or_na(h["overdue_90_plus"], h["outstanding_data_as_of"]), AMBER if (isinstance(h["overdue_90_plus"], (int, float)) and h["overdue_90_plus"] > 0) else DARK_GREEN),
            ("Stock value", _amount_or_na(h["stock_value"], h["stock_value_as_of"]), DARK_BLUE),
            ("Critical stock items", _count_or_na(h["critical_stock_items"]), RED if (isinstance(h["critical_stock_items"], int) and h["critical_stock_items"] > 0) else DARK_GREEN),
            # Owner request, 2026-12-13 -- what we OWE and whether we are
            # PROFITABLE. Put here, in the existing tile grid, rather than
            # in a section of their own: the report already filled the
            # owner's three-page budget, and a new tile row plus a new
            # section header cost most of a page between them.
            ("We owe (Sundry Creditors)", _amount_or_na(pay.get("total"), pay.get("data_as_of")), RED),
            ("Net profit (FY to date)", _amount_or_na(pnl.get("net_profit"), None), DARK_BLUE),
        ]
        elements += self._section_header("Headline", "\U0001F4CA")
        elements.append(self._headline_tiles(tiles))
        elements.append(Spacer(1, 5))

        # ── Today's actions ──────────────────────────────────────
        # The title counts what is actually listed (owner requirement,
        # 2026-12-08) and the wording now comes from report_engine_v2.
        # todays_actions_heading() — the ONE place it is worded, shared
        # with both email bodies, which until 2026-12-13 carried their
        # own hard-coded count and announced three over a list of two.
        from agent_core.daily_reporting.report_engine_v2 import todays_actions_heading

        actions = v2["todays_actions"]
        elements += self._section_header(todays_actions_heading(actions), "✅")
        if actions:
            for a in actions:
                elements.append(Paragraph(f"&bull; <b>{a['action']}</b> &mdash; {a['why']}", self.normal_style))
        else:
            elements.append(self._no_data_line("No specific action items stand out today."))
        elements.append(Spacer(1, 5))

        # ── Sales ────────────────────────────────────────────────
        s = v2["sales"]
        elements += self._section_header("Sales", "\U0001F4E6")
        # Month-to-date and FY-to-date are ALREADY two of the six
        # Headline tiles at the top of this page. Repeating them as tiles
        # here said the same thing twice and cost a full tile row
        # (owner requirements, 2026-12-08: say it once; two pages).
        # Only "Yesterday" is new information, so it is a line.
        elements.append(Paragraph(
            f"Yesterday's sales: <b>{_amount_or_na(s['yesterday']['total'], s['yesterday']['data_as_of'])}</b>",
            self.normal_style,
        ))
        elements.append(Spacer(1, 4))
        if s["top_customers"]:
            elements.append(Paragraph("Top 5 customers this month", self.subheading_style))
            elements.append(self._wrap_table(
                ["Customer", "Sales amount"],
                [[c["name"], _inr(c["amount"])] for c in s["top_customers"]],
                col_widths=[120 * mm, 60 * mm], left_align_cols={0},
            ))
            elements.append(Spacer(1, 4))
        if s["top_products"]:
            elements.append(Paragraph("Top 5 products this month", self.subheading_style))
            elements.append(self._wrap_table(
                ["Product", "Sales amount"],
                [[p["name"], _inr(p["amount"])] for p in s["top_products"]],
                col_widths=[120 * mm, 60 * mm], left_align_cols={0},
            ))
        if not s["top_customers"] and not s["top_products"]:
            # Said once, plainly. This used to read "No sales recorded
            # this month yet (Not available as at 2026-10-05)." — two
            # contradictory statements wrapped around each other: either
            # there were no sales, or we do not know. Say which.
            if s["month_to_date"]["total"] == NOT_AVAILABLE:
                elements.append(self._no_data_line(f"Sales data has not been received for this month (latest data: {s['data_as_of'] or 'none on file'})."))
            else:
                elements.append(self._no_data_line("No sales recorded this month yet."))
        elements.append(Spacer(1, 5))

        # ── Collections ──────────────────────────────────────────
        c = v2["collections"]
        elements += self._section_header("Collections", "\U0001F4B0")
        elements.append(self._headline_tiles([
            ("Receipts, last 7 days", _amount_or_na(c["receipts_last_7_days"]["total"], c["receipts_last_7_days"]["data_as_of"]), DARK_GREEN),
            ("Overdue &gt; 90 days", _amount_or_na(c["overdue_total_90_plus"], c["data_as_of"]), AMBER),
        ]))
        elements.append(Spacer(1, 4))
        if c["aging"]:
            elements.append(Paragraph("Ageing summary", self.subheading_style))
            elements.append(self._wrap_table(
                ["Age of bill", "Amount outstanding"],
                [[bucket, _inr(amount)] for bucket, amount in c["aging"].items()],
                col_widths=[90 * mm, 90 * mm],
            ))
            # Owner requirement, 2026-12-08: the headline total must equal
            # the buckets, or the report must say why not. It does not,
            # for a real reason (two disagreeing Tally reports), so the
            # relationship is stated here instead of left for Sir to
            # notice that the column does not add to the tile above.
            rec = v2.get("outstanding_reconciliation") or {}
            # TWO short lines, composed in report_engine_v2.reconcile_
            # outstanding() so the email shows the same text. This used to
            # print three paragraphs, the last of which said "the ageing
            # buckets BELOW" about the table directly ABOVE it (owner
            # report, 2026-12-13).
            for line in rec.get("summary_lines") or []:
                elements.append(Paragraph(line, self.normal_style))
            if rec.get("buckets_match_bill_wise") is False:
                # This one IS a defect — same rows, so they must agree.
                elements.append(Paragraph(
                    f"DATA ERROR: the ageing buckets add to {_inr(rec['ageing_bucket_total'])}, "
                    f"but the bill register totals {_inr(rec['bill_wise_total'])} "
                    f"(difference {_inr(rec['buckets_vs_bill_wise_difference'])}).",
                    self.alert_style,
                ))
            elements.append(Spacer(1, 4))
        else:
            elements.append(self._no_data_line(f"Ageing summary is {_amount_or_na(NOT_AVAILABLE, c['data_as_of'])}."))
        if c["top_overdue_customers"]:
            shown = len(c["top_overdue_customers"])
            total_parties = c.get("overdue_party_count", shown)
            heading = f"Top {shown} overdue customers"
            if c.get("overdue_parties_not_shown"):
                heading += f" of {total_parties} — full list on the Outstanding page"
            elements.append(Paragraph(heading, self.subheading_style))
            elements.append(self._wrap_table(
                ["Customer", "Overdue amount", "Overdue by"],
                [[o["client_name"], _inr(o["overdue_amount"]), o["days_overdue_label"]] for o in c["top_overdue_customers"]],
                col_widths=[90 * mm, 50 * mm, 40 * mm], left_align_cols={0},
            ))
        else:
            elements.append(self._no_data_line("No customers currently overdue by more than 90 days."))
        elements.append(Spacer(1, 5))

        # ── Stock ────────────────────────────────────────────────
        # Payables detail -- owner request, 2026-12-13. The two headline
        # figures are tiles above; only what a tile cannot carry lives
        # here, and it is kept to one line plus one table to stay inside
        # the owner's three-page budget.
        if pay.get("data_source_warning_needed") or (pnl.get("data_source") and not pnl.get("is_real_tally_data")):
            elements.append(Paragraph(
                f'<font color="#C62828"><b>P&amp;L basis: {pnl.get("data_source")} &mdash; NOT real accounting data.</b></font>',
                self.normal_style,
            ))
        if pay.get("top_suppliers"):
            # Owner requirement, 2026-12-13: the Balance Sheet figure is
            # THE headline (the "We owe (Sundry Creditors)" tile above),
            # and the bill-wise figure is a ONE-LINE note underneath with
            # the difference named. It previously read as two competing
            # totals with no statement of which one leads.
            if pay.get("bill_wise_total") not in (None, NOT_AVAILABLE):
                note = (
                    f"<b>Payables</b> &mdash; the headline above is Tally's Balance Sheet Sundry Creditors "
                    f"balance ({_inr_paise(pay.get('total'))}). Bill-wise register: "
                    f"{_inr_paise(pay['bill_wise_total'])} across {_count_or_na(pay.get('bill_count'))} bills "
                    f"from {_count_or_na(pay.get('supplier_count'))} suppliers. "
                    "Difference = supplier payments on account, not allocated to bills in Tally."
                )
            else:
                note = (
                    f"<b>Payables</b> &mdash; {_count_or_na(pay.get('supplier_count'))} suppliers with open "
                    "bills. Tally's bill-wise register is not available."
                )
            elements.append(Paragraph(note, self.normal_style))
            elements.append(self._wrap_table(
                ["Top suppliers by open amount", "Open amount", "Bills", "Oldest"],
                [[sup["name"], _inr(sup["amount"]), str(sup["bill_count"]), _days_or_na(sup["max_overdue_days"])]
                 for sup in pay["top_suppliers"]],
                col_widths=[85 * mm, 45 * mm, 20 * mm, 30 * mm], left_align_cols={0},
            ))
            elements.append(Spacer(1, 5))
        elif pay.get("total") == NOT_AVAILABLE:
            elements.append(self._no_data_line("Payables data has not been received from Tally."))
            elements.append(Spacer(1, 5))

        st = v2["stock"]
        elements += self._section_header("Stock", "\U0001F4E6")
        elements.append(self._headline_tiles([
            ("Stock value", _amount_or_na(st["stock_value"], st["stock_value_as_of"]), DARK_BLUE),
            # Label corrected 2026-12-13 with the count itself: critical
            # now means zero stock OR <= 3 days of cover (with demand in
            # the last 90 days), which is exactly the "needs action" list
            # printed below and exactly the Headline tile at the top.
            ("Critical (0 stock or &le; 3 days cover)", _count_or_na(st["critical_count"]), RED),
            ("Watch (&le; 7 days cover)", _count_or_na(st["watch_count"]), AMBER),
        ]))
        elements.append(Spacer(1, 4))

        def _stock_rows(items: list[dict[str, Any]]) -> list[list[str]]:
            return [[i["product_name"], f"{i['current_stock']:.0f}", _days_or_na(i["days_of_cover"]), _days_or_na(i["reorder_qty"])] for i in items]

        # Owner requirement, 2026-12-08: only items with real demand in the
        # last 90 days reach this list (the engine filters them), it is
        # capped at the top 15 by urgency, and anything beyond that is a
        # count. The old report listed every zero-stock catalogue entry,
        # which is most of what made it six pages.
        action_items = st.get("action_items") or []
        if action_items:
            total = st.get("action_items_total", len(action_items))
            heading = f"Needs action &mdash; running out, with demand in the last 90 days ({total})"
            if st.get("action_items_not_shown"):
                heading += f" &mdash; top {len(action_items)} shown"
            elements.append(Paragraph(heading, self.subheading_style))
            elements.append(self._wrap_table(
                ["Item", "Current stock", "Days of cover", "Suggested reorder qty"],
                _stock_rows(action_items),
                col_widths=[90 * mm, 30 * mm, 30 * mm, 30 * mm], left_align_cols={0},
            ))
            if st.get("action_items_not_shown"):
                elements.append(Paragraph(
                    f"{st['action_items_not_shown']} more item(s) below these — see the annex.",
                    self.normal_style,
                ))
            elements.append(Spacer(1, 4))
        else:
            elements.append(self._no_data_line("No moving item is critical or out of stock."))

        # Dead stock: a single count, never a list (owner requirement).
        dead = st.get("dead_stock_count")
        if isinstance(dead, int) and dead > 0:
            elements.append(Paragraph(
                f"{dead} item(s) are at zero stock with no movement in 90 days — not listed, no action implied.",
                self.normal_style,
            ))
            elements.append(Spacer(1, 4))
        if st["negative_stock"]:
            elements.append(Paragraph(f"Negative stock — needs correction in Tally ({len(st['negative_stock'])})", self.alert_style))
            elements.append(self._wrap_table(
                ["Item", "Current stock"],
                [[i["product_name"], f"{i['current_stock']:.0f}"] for i in st["negative_stock"]],
                col_widths=[120 * mm, 60 * mm], left_align_cols={0},
            ))
        if st.get("exception"):
            elements.append(Paragraph(st["exception"], self.alert_style))
        elements.append(Spacer(1, 5))

        # ── Dispatch ─────────────────────────────────────────────
        d = v2["dispatch"]
        elements += self._section_header("Dispatch", "\U0001F69A")
        if d["rows"]:
            pretty = _pretty_date(d["as_of_date"]) or d["as_of_date"]
            elements.append(Paragraph(f"Most recent dispatch day: {pretty}", self.subheading_style))
            elements.append(self._wrap_table(
                ["Customer", "Place", "Items", "Qty", "Transporter", "LR no."],
                [[r["customer"], r["place"], r["items"], r["qty"], r["transporter"], r["lr_no"]] for r in d["rows"]],
                col_widths=[35 * mm, 25 * mm, 45 * mm, 20 * mm, 25 * mm, 30 * mm], left_align_cols={0, 1, 2},
            ))
        else:
            elements.append(self._no_data_line(d.get("exception", "No dispatch data available.")))
        elements.append(Spacer(1, 5))

        # ── Tenders ──────────────────────────────────────────────
        t = v2["tenders"]
        elements += self._section_header("Tenders", "\U0001F4DD")
        if t["deadlines_next_7_days"]:
            elements.append(Paragraph("Deadlines in the next 7 days", self.subheading_style))
            elements.append(self._wrap_table(
                ["Buyer", "Deadline", "Date", "Days left"],
                [[dl.get("buyer", ""), dl.get("deadline_label", ""), dl.get("deadline_date", ""), str(dl.get("days_remaining", ""))] for dl in t["deadlines_next_7_days"]],
                col_widths=[70 * mm, 50 * mm, 30 * mm, 30 * mm], left_align_cols={0, 1},
            ))
        else:
            elements.append(self._no_data_line("No tender deadlines in the next 7 days."))
        elements.append(Spacer(1, 4))
        if t["new_gem_leads"]:
            elements.append(Paragraph(f"New GeM leads ({len(t['new_gem_leads'])})", self.subheading_style))
            elements.append(self._wrap_table(
                ["Client", "Items", "Validity"],
                [[l.get("client_name", ""), l.get("items_summary", ""), l.get("validity", "")] for l in t["new_gem_leads"]],
                col_widths=[60 * mm, 90 * mm, 30 * mm], left_align_cols={0, 1},
            ))
        else:
            elements.append(self._no_data_line("No new GeM leads."))
        elements.append(Spacer(1, 5))

        # ── Approvals and quotations ─────────────────────────────
        aq = v2["approvals_and_quotations"]
        elements += self._section_header("Pending approvals and quotations", "\U0001F4CB")
        # Two numbers do not need two full tiles (owner requirement,
        # 2026-12-08: two pages). A single line carries the same figures
        # in a fifth of the vertical space, and this section was the one
        # block tipping the report onto a third page.
        elements.append(Paragraph(
            f"<b>{_count_or_na(aq['pending_approvals_count'])}</b> approval(s) pending &nbsp;&middot;&nbsp; "
            f"<b>{_count_or_na(aq['pending_quotations_count'])}</b> quotation(s) open and awaiting follow-up",
            self.normal_style,
        ))
        # Owner requirement, 2026-12-13: say what "open" means, in one
        # line, rather than leaving a count the reader cannot sanity-check
        # (the 13-Dec report claimed 98 of 111 quotations ever written).
        if aq.get("pending_quotations_basis"):
            elements.append(Paragraph(
                f'<font size="7.5" color="#757575">{aq["pending_quotations_basis"]}</font>',
                self.normal_style,
            ))
        elements.append(Spacer(1, 4))
        if aq["pending_approvals_top5"]:
            elements.append(Paragraph("Top pending approvals", self.subheading_style))
            elements.append(self._wrap_table(
                ["Recommended action", "Reason", "Risk"],
                [[a["recommended_action"], a["reason"], a["risk_level"]] for a in aq["pending_approvals_top5"]],
                col_widths=[70 * mm, 80 * mm, 30 * mm], left_align_cols={0, 1},
            ))
            elements.append(Spacer(1, 4))
        if aq["pending_quotations_top5"]:
            elements.append(Paragraph("Top open quotations", self.subheading_style))
            elements.append(self._wrap_table(
                ["Client", "Quotation amount", "Quoted on", "Days left"],
                [[q["client"], _inr(q["amount"]), _pretty_date(q.get("quote_date")) or "&mdash;",
                  _count_or_na(q.get("days_to_expiry"))] for q in aq["pending_quotations_top5"]],
                col_widths=[85 * mm, 45 * mm, 28 * mm, 22 * mm], left_align_cols={0},
            ))
        if not aq["pending_approvals_top5"] and not aq["pending_quotations_top5"]:
            elements.append(self._no_data_line("Nothing pending approval or quotation follow-up."))
        elements.append(Spacer(1, 5))

        # ── Data notes ───────────────────────────────────────────
        elements += self._section_header("Data notes", "ℹ")
        for note in v2["data_notes"]:
            elements.append(Paragraph(f"&bull; {note}", self.normal_style))
        if not v2["data_notes"]:
            elements.append(self._no_data_line("No data-freshness notes for this report."))

        # ── ANNEX (opt-in only) ──────────────────────────────────
        # Owner requirement, 2026-12-08: the full stock list is an annex,
        # off by default, so Sir's copy stays short. Nothing is deleted —
        # it simply is not printed unless asked for.
        annex_items = (v2.get("stock") or {}).get("all_items_for_annex") or []
        if include_annex and annex_items:
            elements.append(PageBreak())
            elements += self._section_header(f"Annex &mdash; full stock list ({len(annex_items)})", "\U0001F4CE")
            elements.append(Paragraph(
                "Every tracked item, including those with no movement in the last 90 days. "
                "The Stock section above lists only items that are running out AND have real demand.",
                self.normal_style,
            ))
            elements.append(Spacer(1, 4))
            elements.append(self._wrap_table(
                ["Item", "Current stock", "Days of cover", "Suggested reorder qty"],
                [[i["product_name"], f"{i['current_stock']:.0f}", _days_or_na(i["days_of_cover"]), _days_or_na(i["reorder_qty"])] for i in annex_items],
                col_widths=[90 * mm, 30 * mm, 30 * mm, 30 * mm], left_align_cols={0},
            ))

        elements += self._footer()

        doc.build(elements, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
        return buffer.getvalue()
