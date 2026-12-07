"""Daily Business Reporting — the calculation engine, Phase 57 Sections
3-5.

Reuses the EXISTING trusted loaders directly — `utils.outstanding_loader`,
`utils.sales_loader`, `utils.stock_loader` — never a second parser. This
module computes nothing about whether a source is fresh (that is Phase
55's job, `agent_core.data_ingestion.freshness` /
`fastapi_service.services.data_ingestion`); it is handed a
`freshness_summary` by its caller (the fastapi_service orchestration
layer, which is allowed to import both agent_core and fastapi_service's
`services.data_ingestion` — agent_core itself never imports
fastapi_service, the same standing boundary Phase 55/56 respected) and
folds that into its own exceptions list.

HONESTY ABOUT WHAT THE REAL DATA SUPPORTS (read before changing this
file): `outstanding_data.xlsx` and `stock_data.xlsx` are periodically
re-exported SNAPSHOTS (confirmed in DATA_FRESHNESS_MATRIX.md and Phase 55's
own report) — there is no separate, dated, per-transaction "payments
received" ledger, no "credit note" data source, and no per-day "inward
stock" transaction log anywhere in this codebase (verified by inspecting
every real source file Phase 55/56 already catalogued). A literal
Opening + Invoices + Debits − Payments − Credits = Closing rollforward,
built entirely from independently-sourced components, is NOT constructible
from real data today. This module therefore computes:

  - Opening: the last real verified/reported closing (Section 2/7's own
    persisted history), or the MD-entered initial opening balance.
  - Closing: the CURRENT real snapshot from the trusted loader — always
    real, always current as of the last successful refresh.
  - Today's invoices / today's dispatch: REAL, independently verifiable,
    date-filtered transaction-level records (sales register has real
    dated rows; the dispatch sheet has real dated rows) — never implied.
  - Payments/adjustments and stock inward: reported as an IMPLIED
    residual (closing − opening − known real movements), explicitly
    labeled "implied, not independently verified" — never presented as a
    directly-sourced figure. This is the honest, disclosed answer to
    Section 3/4's own explicit "distinguish unavailable figures from
    zero... flag discrepancies rather than silently altering balances."
"""
from __future__ import annotations

from datetime import date as date_cls
from typing import Any

UNAVAILABLE = "NOT_AVAILABLE"


def _fmt_date(d: date_cls) -> str:
    return d.isoformat()


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        f = float(value)
        return f if f == f else default  # filter NaN
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Outstanding
# ---------------------------------------------------------------------------


def _load_today_invoices(report_date: date_cls) -> tuple[float, int, list[str]]:
    """Real, date-filtered invoice total for report_date from the real
    sales register. Returns (total_amount, count, exceptions)."""
    exceptions: list[str] = []
    try:
        from utils.sales_loader import get_available_years, load_register_by_year

        years = get_available_years()
        if not years:
            return 0.0, 0, ["Sales register: no fiscal years detected — today's invoice total is NOT_AVAILABLE, not zero."]
        # The report date's fiscal year is the only one that can contain it;
        # try every loaded year defensively rather than guessing the mapping.
        total = 0.0
        count = 0
        found_any_year_data = False
        for year in years:
            df = load_register_by_year(year)
            if df is None or df.empty or "date" not in df.columns:
                continue
            found_any_year_data = True
            import pandas as pd

            matches = df[pd.to_datetime(df["date"], errors="coerce").dt.date == report_date]
            if not matches.empty:
                total += _safe_float(matches["gross_total"].sum()) if "gross_total" in matches.columns else 0.0
                count += len(matches)
        if not found_any_year_data:
            exceptions.append("Sales register: no year's data could be loaded — today's invoice total is NOT_AVAILABLE.")
        return total, count, exceptions
    except Exception as exc:  # noqa: BLE001
        return 0.0, 0, [f"Sales register: real invoice total for {report_date.isoformat()} could not be computed ({exc}) — reported as NOT_AVAILABLE, not zero."]


def compute_outstanding_section(
    report_date: date_cls,
    opening_total: float | None,
    opening_by_customer: dict[str, float] | None,
    opening_is_available: bool,
) -> dict[str, Any]:
    exceptions: list[str] = []

    # Fix 1 (F9, 2026-11-12) — closing_total is now Tally's own Balance
    # Sheet "Sundry Debtors" group total, the SAME single shared function
    # (smart_accounts.calculate_outstanding_analysis()) every other
    # TOTAL-outstanding surface in this app uses. Previously this summed
    # utils/outstanding_loader.py's bill-wise per-customer rollup instead
    # — a real but different, non-reconciling figure (see F6/F9) — which
    # is kept below as clearly-labelled bill-wise detail only, never the
    # headline closing figure.
    closing_total: Any = UNAVAILABLE
    closing_total_source: Any = UNAVAILABLE
    # Added 2026-12-07 — the reconciling line the owner asked to appear
    # "on every page, dashboard, PermaBot and the daily report", so the
    # headline here never stands alone without the bill-wise figure it
    # differs from.
    closing_total_reconciling_line: Any = UNAVAILABLE
    headline_source_label: Any = UNAVAILABLE
    try:
        from smart_accounts import calculate_outstanding_analysis

        canonical = calculate_outstanding_analysis()
        recon = canonical.get("reconciliation") or {}
        if recon.get("comparable"):
            closing_total_reconciling_line = recon.get("reconciling_line")
        headline_source_label = (canonical.get("headline_source") or {}).get("label", UNAVAILABLE)
        if canonical.get("total_outstanding") is not None:
            closing_total = round(_safe_float(canonical["total_outstanding"]), 2)
            closing_total_source = canonical.get("source")
        else:
            exceptions.append("Tally's Balance Sheet Sundry Debtors total is NOT_AVAILABLE — closing outstanding is NOT_AVAILABLE, never assumed zero.")
    except Exception as exc:  # noqa: BLE001
        exceptions.append(f"Tally Balance Sheet outstanding total could not be computed ({exc}) — closing outstanding is NOT_AVAILABLE, never zero.")

    # Bill-wise per-customer + ageing detail (Tally's "Bills Receivable"
    # rollup, via utils/outstanding_loader.py) — additive detail only.
    # Does NOT reconcile with closing_total above (known gap, see F6) and
    # must never be read as the company's total outstanding.
    closing_by_customer: dict[str, float] = {}
    bill_wise_total: Any = UNAVAILABLE
    aging: dict[str, float] = {}
    customers: list[dict[str, Any]] = []
    try:
        from utils.outstanding_loader import load_outstanding

        data = load_outstanding()
        df = data.get("sheet1")
    except Exception as exc:  # noqa: BLE001
        df = None
        exceptions.append(f"Bill-wise outstanding detail could not be loaded ({exc}) — per-customer/ageing detail is NOT_AVAILABLE.")

    import pandas as pd

    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        exceptions.append("Bill-wise outstanding register loaded but returned no rows — per-customer/ageing detail is NOT_AVAILABLE, not zero.")
    else:
        bill_wise_total = round(_safe_float(df["total_outstanding"].sum()) if "total_outstanding" in df.columns else 0.0, 2)
        if "client_name" in df.columns and "total_outstanding" in df.columns:
            grouped = df.groupby("client_name")["total_outstanding"].sum()
            for name, amount in grouped.items():
                closing_by_customer[str(name)] = round(_safe_float(amount), 2)
            top = grouped.sort_values(ascending=False).head(25)
            for name, amount in top.items():
                row = df[df["client_name"] == name].iloc[0]
                customers.append(
                    {
                        "client_name": str(name),
                        "closing_balance": round(_safe_float(amount), 2),
                        "aging_category": str(row.get("aging_category", "")) if "aging_category" in df.columns else UNAVAILABLE,
                        "due_date": str(row.get("due_date", "")) if "due_date" in df.columns and pd.notna(row.get("due_date")) else UNAVAILABLE,
                    }
                )
        for col, label in [
            ("days_0_30", "0-30"), ("days_30_60", "30-60"), ("days_60_90", "60-90"),
            ("days_90_180", "90-180"), ("days_180_360", "180-360"), ("days_360_plus", "360+"),
        ]:
            if col in df.columns:
                aging[label] = round(_safe_float(df[col].sum()), 2)
        if not aging:
            exceptions.append("Bill-wise outstanding register has no reliable aging/due-date columns — ageing is NOT_AVAILABLE, not fabricated.")

    invoices_total, invoices_count, invoice_exceptions = _load_today_invoices(report_date)
    exceptions.extend(invoice_exceptions)

    implied: Any = UNAVAILABLE
    if opening_is_available and isinstance(closing_total, (int, float)):
        implied = round(closing_total - opening_total - invoices_total, 2)  # type: ignore[operator]
    elif not opening_is_available:
        exceptions.append("No verified opening outstanding balance exists yet (Section 2 setup not completed) — net movement and implied payments/adjustments are NOT_AVAILABLE.")

    return {
        "closing_total": closing_total,
        "closing_total_source": closing_total_source,
        # The headline figure never travels alone — see the
        # reconciling-line comment where these are computed.
        "headline_source_label": headline_source_label,
        "closing_total_reconciling_line": closing_total_reconciling_line,
        "closing_by_customer": closing_by_customer,
        "bill_wise_total": bill_wise_total,
        "bill_wise_note": (
            "closing_by_customer/bill_wise_total/aging/customers below are bill-wise "
            "detail from Tally's Bills Receivable report — a partial, per-bill view "
            "that does NOT reconcile with closing_total, which is Tally's own Balance "
            "Sheet Sundry Debtors total (the authoritative figure; see Fix 1 / F9)."
        ),
        "opening_total": opening_total if opening_is_available else UNAVAILABLE,
        "today_invoices_total": round(invoices_total, 2),
        "today_invoices_count": invoices_count,
        "implied_payments_and_adjustments": implied,
        "implied_payments_note": (
            "This figure is a mathematical residual (closing - opening - today's invoices), "
            "NOT an independently sourced payments/credit-note ledger — no such ledger exists in the "
            "authoritative source data. Treat it as an estimate of net collections/adjustments, not a verified figure."
        ),
        "aging": aging,
        "customers": customers,
        "exceptions": exceptions,
    }


# ---------------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------------


def compute_stock_section(
    report_date: date_cls,
    opening_by_product: dict[str, float] | None,
    opening_is_available: bool,
    low_stock_threshold: float,
) -> dict[str, Any]:
    exceptions: list[str] = []
    try:
        from utils.stock_loader import get_dispatch_df, load_stock_data

        stock_df = load_stock_data()
    except Exception as exc:  # noqa: BLE001
        return {
            "closing_total_units": UNAVAILABLE,
            "closing_by_product": {},
            "low_stock": [],
            "negative_stock": [],
            "dispatch_today": [],
            "dispatch_today_total_qty": UNAVAILABLE,
            "exceptions": [f"Stock register could not be loaded ({exc}) — closing stock is NOT_AVAILABLE, never assumed zero."],
        }

    import pandas as pd

    if stock_df is None or stock_df.empty:
        exceptions.append("Stock register loaded but returned no rows — closing stock is NOT_AVAILABLE, never zero.")
        closing_by_product: dict[str, float] = {}
        low_stock: list[dict[str, Any]] = []
        negative_stock: list[dict[str, Any]] = []
    else:
        closing_by_product = {}
        low_stock = []
        negative_stock = []
        # MASTER TASK v3, Item 6 (2026-11-10): service items (surveys,
        # audits, demo, maintenance charges) are not physical inventory —
        # excluded here too, same is_service_item field stock_summary.py's
        # classifier already produces on the Tally path (load_stock_data()
        # carries it through via utils/stock_loader.py's _load_stock_from_
        # Tally()). The Excel path has no such column — unaffected, same
        # pre-existing gap already documented elsewhere in this app.
        physical_stock_df = (
            stock_df[~stock_df["is_service_item"]] if "is_service_item" in stock_df.columns else stock_df
        )
        for _, row in physical_stock_df.iterrows():
            name = str(row.get("product_name", "")).strip()
            if not name:
                continue
            qty = _safe_float(row.get("current_stock"))
            closing_by_product[name] = closing_by_product.get(name, 0.0) + qty

        for name, qty in closing_by_product.items():
            if qty < 0:
                negative_stock.append({"product_name": name, "current_stock": round(qty, 2)})
            elif qty <= low_stock_threshold:
                low_stock.append({"product_name": name, "current_stock": round(qty, 2), "threshold": low_stock_threshold})

    try:
        dispatch_df = get_dispatch_df()
    except Exception as exc:  # noqa: BLE001
        dispatch_df = None
        exceptions.append(f"Dispatch records could not be loaded ({exc}) — today's dispatch is NOT_AVAILABLE.")

    dispatch_today: list[dict[str, Any]] = []
    dispatch_today_qty: Any = UNAVAILABLE
    if dispatch_df is not None and not dispatch_df.empty and "inv_date" in dispatch_df.columns:
        matches = dispatch_df[pd.to_datetime(dispatch_df["inv_date"], errors="coerce").dt.date == report_date]
        total_qty = 0.0
        for _, row in matches.iterrows():
            qty = _safe_float(row.get("qty"))
            total_qty += qty
            dispatch_today.append(
                {
                    "date": str(row.get("inv_date", ""))[:10],
                    "customer": str(row.get("customer", "")),
                    "product": str(row.get("product", "")),
                    "quantity": qty,
                    "unit": str(row.get("qty_display", "")).replace(str(int(qty)) if qty == int(qty) else "", "").strip() or UNAVAILABLE,
                    "reference": str(row.get("dkt_no") or row.get("inv_no") or ""),
                    "location": str(row.get("delivery_place", "")) or UNAVAILABLE,
                }
            )
        dispatch_today_qty = round(total_qty, 2)
    elif dispatch_df is not None and dispatch_df.empty:
        dispatch_today_qty = 0.0  # a genuinely empty, successfully-loaded dispatch log is a real zero
    elif dispatch_df is not None:
        exceptions.append("Dispatch records have no reliable date column — today's dispatch is NOT_AVAILABLE, not zero.")

    closing_total_units = round(sum(closing_by_product.values()), 2) if closing_by_product else UNAVAILABLE

    implied_inward: Any = UNAVAILABLE
    if opening_is_available and isinstance(closing_total_units, (int, float)) and isinstance(dispatch_today_qty, (int, float)):
        opening_total_units = round(sum((opening_by_product or {}).values()), 2)
        implied_inward = round(closing_total_units - opening_total_units + dispatch_today_qty, 2)
    elif not opening_is_available:
        exceptions.append("No verified opening stock balance exists yet (Section 2 setup not completed) — implied inward quantity is NOT_AVAILABLE.")

    return {
        "closing_total_units": closing_total_units,
        "closing_by_product": {k: round(v, 2) for k, v in closing_by_product.items()},
        "low_stock": low_stock,
        "negative_stock": negative_stock,
        "dispatch_today": dispatch_today,
        "dispatch_today_total_qty": dispatch_today_qty,
        "implied_inward_today": implied_inward,
        "implied_inward_note": (
            "This figure is a mathematical residual (closing - opening + today's dispatch), "
            "NOT an independently sourced daily inward/goods-receipt ledger — no such per-day ledger exists in the "
            "authoritative source data (the Stock sheet is a running snapshot, not a dated transaction log)."
        ),
        "exceptions": exceptions,
    }


# ---------------------------------------------------------------------------
# Top-level report
# ---------------------------------------------------------------------------


def compute_daily_report(
    report_date: date_cls,
    opening_record: dict[str, Any] | None,
    previous_report: dict[str, Any] | None,
    freshness_summary: list[dict[str, Any]] | None = None,
    low_stock_threshold: float = 10.0,
) -> dict[str, Any]:
    """Pure computation — no I/O beyond the real trusted loaders, no
    persistence (the caller decides whether/when to persist). `opening_record`
    is the Section 2 MD-entered baseline (dict form of
    OpeningBalanceRecord), `previous_report` is the prior day's already-
    computed+persisted report (if any) — whichever is more recent/relevant
    is chosen by the caller and passed in as the opening source for THIS
    report; this function never guesses which one to prefer."""
    exceptions: list[str] = []

    opening_is_available = opening_record is not None
    opening_total = _safe_float(opening_record.get("outstanding_total")) if opening_record else None
    opening_by_customer = opening_record.get("outstanding_by_customer") if opening_record else None
    opening_by_product = opening_record.get("stock_by_product") if opening_record else None

    if not opening_is_available:
        exceptions.append(
            "Opening balances have not been set up yet (Section 2) — this report shows only real current "
            "closing figures and today's real transaction-level movements; no rollforward/net-movement figures are available."
        )

    outstanding = compute_outstanding_section(report_date, opening_total, opening_by_customer, opening_is_available)
    stock = compute_stock_section(report_date, opening_by_product, opening_is_available, low_stock_threshold)

    exceptions.extend(outstanding["exceptions"])
    exceptions.extend(stock["exceptions"])

    if freshness_summary:
        for source in freshness_summary:
            status = source.get("status")
            # Real bug fix, 2026-11-20 — "data as of <date>" is now
            # included whenever the source actually has one, so a
            # genuinely-stale source produces a clear, dated disclosure
            # (owner's own explicit instruction) instead of a vague
            # "may not reflect the latest data" with no date at all.
            as_of = source.get("data_as_of")
            as_of_clause = f" Data as of {as_of}." if as_of else ""
            if status in ("FAILED", "NOT_AVAILABLE"):
                exceptions.append(f"Source '{source.get('display_name', source.get('source_id'))}' is {status}: {source.get('last_error') or 'no further detail'}.{as_of_clause}")
            elif status == "STALE":
                exceptions.append(f"Source '{source.get('display_name', source.get('source_id'))}' has a detected but not-yet-refreshed change (STALE) — figures below may not reflect the very latest data.{as_of_clause}")
            elif status == "NEVER_SYNCED":
                exceptions.append(f"Source '{source.get('display_name', source.get('source_id'))}' has never been refreshed through the Data Ingestion pipeline — figures below reflect whatever the underlying loader currently holds, unverified for change since last process start.")

    all_data_fresh = not any(
        (freshness_summary or []) and s.get("status") in ("FAILED", "NOT_AVAILABLE", "STALE") for s in (freshness_summary or [])
    )

    return {
        "report_date": _fmt_date(report_date),
        "timezone": "Asia/Kolkata",
        "opening_setup_verified": bool(opening_record and opening_record.get("verified")),
        "outstanding": outstanding,
        "stock": stock,
        "exceptions": exceptions,
        "has_exceptions": len(exceptions) > 0,
        "all_sources_fresh": all_data_fresh,
        # Real bug fix, 2026-11-20 — per-source freshness/as-of date,
        # keyed by display_name, so a caller (the PDF, the email body)
        # can show "data as of <date>" next to EACH figure rather than
        # only in the Exceptions section. Empty dict when no
        # freshness_summary was supplied at all (e.g. a bare unit test).
        "data_freshness": {
            s.get("display_name", s.get("source_id")): {"status": s.get("status"), "data_as_of": s.get("data_as_of")}
            for s in (freshness_summary or [])
        },
    }
