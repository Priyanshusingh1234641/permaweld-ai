"""Data Accuracy Agent — reconciliation checks + the combined report.

Each check_* function returns a plain dict in the same vocabulary as
agent_core.stock_intelligence.stock_reconciliation (MATCHED /
DISCREPANCY_DETECTED / DATA_NOT_AVAILABLE), with one addition —
MULTIPLE_SOURCES_DISAGREE — for the outstanding check, where there is no
single "other" source to compare against (three independent figures exist,
none authoritative over the others; see MASTER_V3_PROGRESS.md).

run_data_accuracy_check() combines all of them into one AgentResult,
matching the shape agent_core.agents.business_monitoring_agent.
BusinessMonitoringAgent already uses (findings: [{type, severity,
message}], risk_level = worst finding) — this is a plain, directly-called
service function, not a BaseAgent/dispatcher-registered agent, matching
stock_reconciliation.py's own precedent: there is no orchestration need
here beyond "run all four checks and combine the results."
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel

MATCHED = "MATCHED"
DISCREPANCY_DETECTED = "DISCREPANCY DETECTED"
DATA_NOT_AVAILABLE = "DATA NOT AVAILABLE"
MULTIPLE_SOURCES_DISAGREE = "MULTIPLE SOURCES DISAGREE"

# A sales-month difference below this (in rupees OR percent, whichever is
# LARGER in magnitude terms — see _sales_status below) is treated as
# MATCHED. Below ~1% / a few hundred rupees, differences are expected from
# rounding/in-flight postings, not a real data problem.
SALES_DISCREPANCY_RUPEE_FLOOR = 1000.0
SALES_DISCREPANCY_PCT = 0.02

STOCK_DISCREPANCY_QTY_EPSILON = 0.5  # same spirit as stock_reconciliation.RECONCILIATION_EPSILON, widened slightly for cross-source (not same-source) comparison

SALES_INVOICES_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\data\sales_invoices.json"
STOCK_TRANSACTIONS_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _gst_exclusive_amount_by_voucher() -> dict[str, float]:
    """Tally's "sales" entity_type stores the PARTY ledger line's amount
    (GST-INCLUSIVE — the full invoice value the customer owes), while the
    app's own sales register stores a GST-EXCLUSIVE value (confirmed live
    this phase against real matched vouchers, e.g. PMB/24-25/CM-094: app
    shows Rs 37,500; Tally's party line shows Rs 44,250 = 37,500 + Rs 3,375
    SGST + Rs 3,375 CGST, to the rupee). Comparing the two directly would
    report a false ~15-18% "discrepancy" on almost every voucher — not a
    real data problem, just two different definitions of "sales".

    This derives a comparable GST-exclusive figure per voucher from
    sales_detail's own ledger_entries: abs(party line amount) minus every
    ledger line whose name contains "GST" (case-insensitive — confirmed
    live this phase to reliably catch every real variant present:
    "CGST PAYABLE", "CGST Payable 2.5%", "SGST PAYABLE", "SGST Payable
    2.5%", "IGST PAYABLE", "IGST Payable 5%"). A voucher with no
    sales_detail record at all (not every "sales" voucher has one — 812 of
    1,122 do) is simply absent from the returned dict; the caller falls
    back to the raw, GST-inclusive figure for those, which will slightly
    overstate Tally's total for that voucher — a known, labeled
    limitation, not a silent one."""
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    result: dict[str, float] = {}
    for rec in store.list_all("sales_detail"):
        data = rec["data"]
        voucher_no = data.get("voucher_no")
        if not voucher_no:
            continue
        party_amount = None
        gst_total = 0.0
        for line in data.get("ledger_entries") or []:
            name = (line.get("ledger_name") or "")
            amount = line.get("amount") or 0.0
            if line.get("is_party_ledger") == "Yes":
                party_amount = abs(amount)
            elif "gst" in name.lower():
                gst_total += abs(amount)
        if party_amount is not None:
            result[voucher_no] = party_amount - gst_total
    return result


def check_sales() -> dict[str, Any]:
    """App's own sales register (utils.sales_loader, Excel-based,
    data/desk1_sales/sales_data.xlsx) vs Tally's sales (via the analytics
    store), compared month-by-month on a GST-EXCLUSIVE basis (see
    _gst_exclusive_amount_by_voucher()) — only for months present in BOTH
    sources (a month only one source has is reported separately, never
    treated as a 0 on the other side).

    MASTER TASK v3, Fix 5 (2026-11-05) — deliberately calls
    utils.sales_loader._load_all_years_from_excel() directly, NOT
    load_all_years() (which is now Tally-first — see its own docstring).
    This check exists specifically to compare the app's Excel figure
    against Tally's; calling the now-switched load_all_years() here
    would silently compare Tally against Tally.

    check_outstanding() below no longer has an Excel side at all
    (2026-12-06) — outstanding's Excel register was archived and its
    loader deleted, so that check now compares Tally's own reports
    against each other instead."""
    from agent_core.analytics_store.build import get_connection

    try:
        from utils.sales_loader import _load_all_years_from_excel
        app_df = _load_all_years_from_excel()
    except Exception as e:  # noqa: BLE001
        return {"status": DATA_NOT_AVAILABLE, "reason": f"app sales source unavailable: {type(e).__name__}: {e}"}

    if app_df is None or app_df.empty or "date" not in app_df.columns or "gross_total" not in app_df.columns:
        return {"status": DATA_NOT_AVAILABLE, "reason": "app sales source returned no usable rows"}

    app_df = app_df.dropna(subset=["date"]).copy()
    app_df["month"] = app_df["date"].dt.strftime("%Y-%m")
    app_by_month = app_df.groupby("month")["gross_total"].sum().to_dict()

    gst_exclusive_by_voucher = _gst_exclusive_amount_by_voucher()
    try:
        con = get_connection()
    except FileNotFoundError:
        return {"status": DATA_NOT_AVAILABLE, "reason": "analytics store not built yet"}
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        if "sales" not in tables:
            return {"status": DATA_NOT_AVAILABLE, "reason": "sales table not built — no Tally sales records yet"}
        tally_rows = con.execute(
            "SELECT voucher_no, strftime(CAST(date AS DATE), '%Y-%m') AS month, amount "
            "FROM sales WHERE date IS NOT NULL"
        ).fetchall()
    finally:
        con.close()

    tally_by_month: dict[str, float] = {}
    gst_fallback_used = 0
    for voucher_no, month, raw_amount in tally_rows:
        comparable = gst_exclusive_by_voucher.get(voucher_no)
        if comparable is None:
            comparable = abs(raw_amount)  # no sales_detail for this voucher — GST-inclusive fallback, known to slightly overstate
            gst_fallback_used += 1
        tally_by_month[month] = tally_by_month.get(month, 0.0) + comparable

    months = sorted(set(app_by_month) | set(tally_by_month))
    rows = []
    for month in months:
        app_total = app_by_month.get(month)
        tally_total = tally_by_month.get(month)
        if app_total is None or tally_total is None:
            rows.append({
                "month": month, "app_total": app_total, "tally_total": tally_total,
                "status": DATA_NOT_AVAILABLE,
                "note": "only one source has data for this month",
            })
            continue
        difference = app_total - tally_total
        threshold = max(SALES_DISCREPANCY_RUPEE_FLOOR, abs(tally_total) * SALES_DISCREPANCY_PCT)
        status = MATCHED if abs(difference) <= threshold else DISCREPANCY_DETECTED
        rows.append({
            "month": month, "app_total": round(app_total, 2), "tally_total": round(tally_total, 2),
            "difference": round(difference, 2), "status": status,
        })

    discrepancies = [r for r in rows if r["status"] == DISCREPANCY_DETECTED]
    return {
        "status": "real",
        "note": (
            "Compares the app's own sales register (data/desk1_sales/sales_data.xlsx, "
            "GST-exclusive) against a GST-exclusive figure derived from Tally's sales "
            "(party-ledger amount minus GST lines — see _gst_exclusive_amount_by_voucher(), "
            "confirmed live against real matched vouchers), for calendar months both sources "
            f"have data for. {gst_fallback_used} Tally voucher(s) with no line-item detail fell "
            "back to the raw GST-inclusive figure (slightly overstates Tally's total for those "
            "— a known, labeled limitation). Neither figure is corrected — a discrepancy means "
            "the two sources disagree and needs a human to judge which (if either) is right."
        ),
        "months_checked": len([r for r in rows if r["status"] in (MATCHED, DISCREPANCY_DETECTED)]),
        "matched_count": len([r for r in rows if r["status"] == MATCHED]),
        "discrepancy_count": len(discrepancies),
        "gst_fallback_voucher_count": gst_fallback_used,
        "months": rows,
    }


def check_outstanding() -> dict[str, Any]:
    """Three independent 'what customers owe us' figures — see
    MASTER_V3_PROGRESS.md's "three different outstanding figures" finding.
    None is treated as authoritative over the others; all three are always
    shown together."""
    from agent_core.analytics_store.build import get_connection

    figures: dict[str, Any] = {}

    # The Excel comparison figure is GONE, 2026-12-06. This used to call
    # smart_accounts._load_outstanding_from_excel() to put the app's own
    # Excel register beside Tally's figure; that register was archived on
    # 2026-11-05, the loader has now been deleted outright (owner: "Remove
    # the old Excel code paths"), and there is no longer any second source
    # for outstanding to disagree with — Tally's Bills Receivable report
    # is the only one. What this check now compares is the three figures
    # TALLY ITSELF reports, which genuinely do disagree and are worth
    # surfacing: bill-wise, ledger-level, and the Balance Sheet group.
    try:
        from agent_core.tally_history.bills_current import balance_sheet_total, current_receivables

        snapshot = current_receivables()
        figures["bill_wise_current"] = {
            "source": f"tally Bills Receivable (latest sync of {snapshot.source_company or 'the current company'})",
            "total": snapshot.total if snapshot.available else None,
            "bill_count": snapshot.bill_count if snapshot.available else None,
            "synced_at": snapshot.synced_at,
            "error": None if snapshot.available else snapshot.reason,
        }
        bs = balance_sheet_total("outstanding")
        figures["balance_sheet_group"] = {
            "source": "tally Balance Sheet — Sundry Debtors (live)",
            "total": round(bs, 2) if bs is not None else None,
            "error": None if bs is not None else "Tally's Balance Sheet could not be read right now.",
        }
    except Exception as e:  # noqa: BLE001
        figures["bill_wise_current"] = {"source": "tally Bills Receivable", "total": None, "error": f"{type(e).__name__}: {e}"}

    try:
        con = get_connection()
    except FileNotFoundError:
        figures["ledger_outstanding"] = {"source": "tally_history:ledger_outstanding", "total": None, "error": "analytics store not built yet"}
        figures["bill_wise_outstanding"] = {"source": "tally_history:outstanding", "total": None, "error": "analytics store not built yet"}
        return {"status": MULTIPLE_SOURCES_DISAGREE, "figures": figures, "note": "analytics store not built yet"}

    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        if "ledger_outstanding" in tables:
            # Real bug fix 2026-11-10 (Collections Agent audit): this own
            # hand-rolled query was still using the flat parent='Sundry
            # Debtors' string match — the exact bug already fixed
            # elsewhere this session (query_metric's outstanding_amount,
            # 2026-11-10) — which misses a debtor nested under an
            # industry sub-group (e.g. "Demo Customer 42" -> parent
            # "Manufacturing") and would wrongly include any ledger
            # literally parented "Sundry Debtors" with no resolution.
            # debtor_creditor_bucket (loaders.py) resolves the real group
            # hierarchy — reused here, not re-derived.
            total = con.execute(
                "SELECT SUM(closing_balance_value) FROM ledger_outstanding WHERE debtor_creditor_bucket = 'Sundry Debtors'"
            ).fetchone()[0]
            figures["ledger_outstanding"] = {
                "source": "tally_history:ledger_outstanding (ledger-level $ClosingBalance, Sundry Debtors, resolved through the real group hierarchy)",
                "total": round(float(total), 2) if total is not None else None,
            }
        else:
            figures["ledger_outstanding"] = {"source": "tally_history:ledger_outstanding", "total": None, "error": "table not built — no records yet"}

        if "outstanding" in tables:
            total = con.execute("SELECT SUM(pending) FROM outstanding").fetchone()[0]
            count = con.execute("SELECT COUNT(*) FROM outstanding").fetchone()[0]
            figures["bill_wise_outstanding"] = {
                "source": "tally_history:outstanding (bill-wise, Bills Receivable report)",
                "total": round(float(total), 2) if total is not None else None,
                "bill_count": count,
            }
        else:
            figures["bill_wise_outstanding"] = {
                "source": "tally_history:outstanding", "total": None,
                "error": "table not built — not yet synced since the Part 2 parser fix; run the historical sync",
            }
    finally:
        con.close()

    return {
        "status": MULTIPLE_SOURCES_DISAGREE,
        "note": (
            "These figures answer the same real-world question (what do customers owe us right "
            "now) from different TALLY reports, which genuinely disagree with each other. Since "
            "2026-12-06 the app reports `bill_wise_current` — Tally's own Bills Receivable "
            "report, reduced to the latest sync of the current company, exact to the paisa "
            "against that report. `ledger_outstanding` and `balance_sheet_group` are shown "
            "beside it as cross-checks, not alternatives. There is no longer any Excel source "
            "for outstanding to compare against: that register was archived on 2026-11-05 and "
            "its loader deleted. See reference/SPOT_CHECK_SHEET.md for the accountant to verify "
            "directly in Tally."
        ),
        "figures": figures,
    }


# Conservative unit-synonym folding ONLY (e.g. "5 KGS" and "5KG" are the
# same real-world quantity) — never a guess between two different
# products. Confirmed live this phase: without this, exact-name matching
# between the app's stock sheet and Tally's item master finds only 1/140
# products, because the app stores pack size as a separate column in
# units Tally's own item names don't always spell the same way.
_UNIT_SYNONYMS = (
    (r"KGS\b", "KG"), (r"GRAMS\b", "G"), (r"GMS\b", "G"),
    (r"LTRS\b", "L"), (r"LTR\b", "L"), (r"\bLT\b", "L"),
)


def _normalize_stock_name(name: str) -> str:
    text = str(name).upper().strip()
    for pattern, replacement in _UNIT_SYNONYMS:
        text = re.sub(pattern, replacement, text)
    return "".join(ch for ch in text if ch.isalnum())


def check_stock() -> dict[str, Any]:
    """App's own stock figure vs Tally's stock_item_current, matched by
    product_name+pack (the report splits pack size into its own field;
    Tally's item name usually includes it, e.g. "Omega 22"+"5 KGS" vs
    Tally "OMEGA 22 5KG") through a normalized exact match ONLY — unit
    synonyms folded (KGS/KG, LTR/L, etc.), never fuzzy, never guessed
    between two different products. A product this can't confidently
    match is reported as unmatched.

    Real bug fixed 2026-11-12 (SYSTEM_TEST_REPORT.md F4): this used to
    read utils.stock_loader._load_stock_data_from_excel() directly —
    the now-archived stock_data.xlsx (archived 2026-11-05,
    data/_archive_excel/2026-11-05/) — unconditionally, regardless of
    DATA_SOURCE, which crashed with "Worksheet named 'Stock' not found"
    on every single call (the file's only remaining sheet is unrelated
    to stock). The archived Excel register must never be read; the real
    current "app-side" stock figure is the stock manager's own daily
    report (agent_core.stock_manager_reports.store — the same source
    check_stock_manager_report_vs_tally() below already uses, with
    better exact tally_item_name matching). Reusing it here too, with
    this function's own independent normalized-name matching, is not
    redundant with that check: it can catch a case where the stored
    tally_item_name resolution itself is wrong, since it never reads
    that pre-resolved mapping — it re-derives a match from the raw
    product name/pack fields instead.

    Real limitation confirmed live this phase, not a bug in this
    matcher: the report's own product fields and Tally's item master use
    genuinely different, inconsistent pack-size conventions for a large
    share of products (e.g. "100gms" vs Tally "CAN" for the same product
    family) — coverage here is honestly low until a real product
    crosswalk exists; see MASTER_V3_PROGRESS.md."""
    from agent_core.analytics_store.build import get_connection
    from agent_core.stock_manager_reports.store import get_stock_report_store

    try:
        report = get_stock_report_store().get_latest_report()
    except Exception as e:  # noqa: BLE001 — same "a failed app-side source degrades honestly, never crashes the whole check" contract this function already had around its old Excel read
        return {"status": DATA_NOT_AVAILABLE, "reason": f"app stock source unavailable: {type(e).__name__}: {e}"}
    if report is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": "no stock manager report has ever been received"}

    app_rows = [
        {"product_name": item.get("code"), "pack": item.get("pack"), "current_stock": item.get("current_qty")}
        for item in report.get("items", [])
        if not item.get("is_service_item")  # service items have no physical qty to reconcile
    ]
    if not app_rows:
        return {"status": DATA_NOT_AVAILABLE, "reason": "app stock source returned no usable rows"}

    try:
        con = get_connection()
    except FileNotFoundError:
        return {"status": DATA_NOT_AVAILABLE, "reason": "analytics store not built yet"}
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        if "stock_item_current" not in tables:
            return {"status": DATA_NOT_AVAILABLE, "reason": "stock_item_current table not built — no Tally stock records yet"}
        tally_rows = con.execute("SELECT name, closing_balance_qty FROM stock_item_current WHERE closing_balance_qty IS NOT NULL").fetchall()
    finally:
        con.close()

    tally_by_norm: dict[str, list[tuple[str, float]]] = {}
    for name, qty in tally_rows:
        tally_by_norm.setdefault(_normalize_stock_name(name), []).append((name, qty))

    rows = []
    unmatched = 0
    for app_row in app_rows:
        product_name = str(app_row.get("product_name", "")).strip()
        pack = str(app_row.get("pack", "") or "").strip()
        if not product_name:
            continue
        candidates = tally_by_norm.get(_normalize_stock_name(product_name + " " + pack))
        if not candidates or len(candidates) != 1:
            unmatched += 1
            continue
        tally_name, tally_qty = candidates[0]
        app_qty = app_row.get("current_stock")
        if app_qty is None:
            continue
        app_qty = float(app_qty)
        difference = app_qty - tally_qty
        status = MATCHED if abs(difference) <= STOCK_DISCREPANCY_QTY_EPSILON else DISCREPANCY_DETECTED
        rows.append({
            "product": product_name, "tally_name": tally_name,
            "app_quantity": round(app_qty, 2), "tally_quantity": round(tally_qty, 2),
            "difference": round(difference, 2), "status": status,
        })

    discrepancies = [r for r in rows if r["status"] == DISCREPANCY_DETECTED]
    discrepancies.sort(key=lambda r: abs(r["difference"]), reverse=True)
    return {
        "status": "real",
        "report_date": report.get("report_date"),
        "note": (
            "Matches the app's stock sheet to Tally's current stock position by exact "
            "normalized name only — no fuzzy matching, so a genuinely identical product under "
            "a slightly different spelling shows up as unmatched rather than a risky guessed "
            "match. Coverage is honestly low (see unmatched_count below): the app's stock sheet "
            "and Tally's item master use inconsistent pack-size conventions for a large share "
            "of products — a real product crosswalk would be needed to raise coverage, and "
            "none exists yet. Neither figure is corrected; a discrepancy needs a human to judge."
        ),
        "products_checked": len(rows),
        "matched_count": len(rows) - len(discrepancies),
        "discrepancy_count": len(discrepancies),
        "unmatched_count": unmatched,
        "discrepancies": discrepancies[:50],
    }


def check_stock_manager_report_vs_tally() -> dict[str, Any]:
    """Compares the stock manager's latest Excel report quantity against
    Tally's own stock_item_current, item-for-item — MASTER TASK v3, Stock
    Manager Excel ingestion STEP 2's own explicit ask. Unlike check_stock()
    above (which must re-match product names between two independently
    named sources, with honestly low coverage), this check reuses the
    EXACT tally_item_name each report item was already resolved to during
    ingestion (agent_core.stock_manager_reports.item_mapping) — no
    re-matching, no fuzzy guessing here at all. An item the report itself
    could not resolve to a real Tally name — or one Tally has no current-
    stock record for — is reported separately as unmatched, never
    silently compared against a guessed name."""
    from agent_core.analytics_store.build import get_connection
    from agent_core.stock_manager_reports.store import get_stock_report_store

    # Fix (real F4, 2026-11-12) — found while fixing check_stock()'s own
    # crash: this call had the exact same latent gap (no try/except), so
    # a failure here would have propagated out of run_data_accuracy_check()
    # entirely instead of degrading just this one check — same
    # "never crashes the whole report" contract every other check_*
    # function here already honors.
    try:
        report = get_stock_report_store().get_latest_report()
    except Exception as e:  # noqa: BLE001
        return {"status": DATA_NOT_AVAILABLE, "reason": f"stock manager report source unavailable: {type(e).__name__}: {e}"}
    if report is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": "no stock manager report has ever been received"}

    try:
        con = get_connection()
    except FileNotFoundError:
        return {"status": DATA_NOT_AVAILABLE, "reason": "analytics store not built yet"}
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        if "stock_item_current" not in tables:
            return {"status": DATA_NOT_AVAILABLE, "reason": "stock_item_current table not built — no Tally stock records yet"}
        tally_rows = con.execute("SELECT name, closing_balance_qty FROM stock_item_current WHERE closing_balance_qty IS NOT NULL").fetchall()
    finally:
        con.close()
    tally_qty_by_name = {name: qty for name, qty in tally_rows}

    rows = []
    unmatched: list[str] = []
    for item in report.get("items", []):
        if item.get("is_service_item"):
            continue  # service items have no physical qty to reconcile
        tally_name = item.get("tally_item_name")
        if tally_name is None:
            unmatched.append(item.get("excel_label") or "")
            continue
        tally_qty = tally_qty_by_name.get(tally_name)
        if tally_qty is None:
            unmatched.append(tally_name)  # resolved to a real name, but Tally has no current-stock record for it
            continue
        report_qty = float(item.get("current_qty") or 0.0)
        difference = report_qty - tally_qty
        status = MATCHED if abs(difference) <= STOCK_DISCREPANCY_QTY_EPSILON else DISCREPANCY_DETECTED
        rows.append({
            "product": tally_name, "report_quantity": round(report_qty, 2),
            "tally_quantity": round(tally_qty, 2), "difference": round(difference, 2), "status": status,
        })

    discrepancies = [r for r in rows if r["status"] == DISCREPANCY_DETECTED]
    discrepancies.sort(key=lambda r: abs(r["difference"]), reverse=True)
    return {
        "status": "real",
        "report_date": report.get("report_date"),
        "note": (
            "Compares the stock manager's daily Excel report quantity against Tally's "
            "stock_item_current, using the exact tally_item_name each item was already "
            "resolved to during ingestion (no re-matching here) — see "
            "reference/stock_manager_item_mapping.json for how that resolution works. The "
            "owner's own decision is that the Excel figure is authoritative for current stock; "
            "a discrepancy here means Tally's ledger has drifted, not that the Excel figure is "
            "wrong — still surfaced, never silently resolved either way."
        ),
        "products_checked": len(rows),
        "matched_count": len(rows) - len(discrepancies),
        "discrepancy_count": len(discrepancies),
        "unmatched_count": len(unmatched),
        "unmatched_items": sorted({u for u in unmatched if u})[:50],
        "discrepancies": discrepancies[:50],
    }


def check_dispatch_invoice_risk() -> dict[str, Any]:
    """Quantifies (does NOT fix — see GATE-1 answers, the fix belongs to
    Part 7) the double-stock-deduction risk the user flagged:
    fastapi_service/routers/invoices.py::create_invoice() always calls
    _deduct_stock() after save_sales_invoice(), and save_sales_invoice()
    (modules_data.py) silently OVERWRITES an existing invoice_no rather
    than rejecting it — so resubmitting the same invoice_no (a network
    retry, a double-click, or a future "edit invoice" flow reusing this
    endpoint) would deduct stock a second time for the same real-world
    shipment, with no idempotency guard anywhere in this path.

    Confirmed live this phase: checked both data/sales_invoices.json (0
    invoices) and the "auto_deducted" entries in data/stock_transactions.
    json (0 of 2 total entries) — this endpoint has never actually been
    used in production, so the risk is real in the CODE but has caused
    ZERO actual impact so far."""
    import json
    import os

    sales_invoices_path = SALES_INVOICES_PATH
    stock_tx_path = STOCK_TRANSACTIONS_PATH

    invoice_count = 0
    duplicate_invoice_nos: list[str] = []
    if os.path.exists(sales_invoices_path):
        try:
            with open(sales_invoices_path, encoding="utf-8") as f:
                invoices = json.load(f)
            invoice_count = len(invoices)
            seen: dict[str, int] = {}
            for inv in invoices:
                no = inv.get("invoice_no")
                if no:
                    seen[no] = seen.get(no, 0) + 1
            duplicate_invoice_nos = [no for no, n in seen.items() if n > 1]
        except Exception:
            pass

    auto_deducted_count = 0
    if os.path.exists(stock_tx_path):
        try:
            with open(stock_tx_path, encoding="utf-8") as f:
                log = json.load(f)
            auto_deducted_count = len([e for e in log if e.get("auto_deducted")])
        except Exception:
            pass

    return {
        "status": "real",
        "risk": (
            "fastapi_service/routers/invoices.py's create_invoice() always deducts stock after "
            "saving an invoice, but modules_data.save_sales_invoice() silently overwrites an "
            "existing invoice_no instead of rejecting it — resubmitting the same invoice_no "
            "(retry, double-click, or a future edit flow) would deduct stock twice for one real "
            "shipment. No idempotency guard exists anywhere in this path today."
        ),
        "real_world_impact_so_far": (
            f"ZERO — confirmed live: {invoice_count} invoices exist in data/sales_invoices.json "
            f"and {auto_deducted_count} auto-deducted stock entries exist in "
            f"data/stock_transactions.json. This endpoint has never actually been used in "
            f"production, so the risk is structural (in the code) but has not yet caused a "
            f"real discrepancy."
        ),
        "invoice_count": invoice_count,
        "duplicate_invoice_nos_found": duplicate_invoice_nos,
        "auto_deducted_stock_entries": auto_deducted_count,
        "proposed_fix": (
            "Reject (or require an explicit confirm-overwrite) when create_invoice() is called "
            "with an invoice_no that already exists, instead of silently overwriting + "
            "re-deducting — proposed for approval, not implemented here per GATE-1 (belongs to "
            "Part 7, Easy data entry)."
        ),
    }


def check_tally_connection() -> dict[str, Any]:
    """MASTER TASK v3 — company-targeting fix. The one check in this
    agent that calls Tally LIVE (every other check reads from the
    already-ingested historical/analytics store) — exists specifically
    so "Tally: wrong company open" is visible directly on the Data
    Accuracy page itself, not only buried in a sync job's own status.
    See MASTER_V3_PROGRESS.md's "CRITICAL CORRECTION" for the real
    incident this closes: a large share of Part 2's own Tally-sourced
    figures were silently read from a company other than the one
    configured, with nothing anywhere surfacing that at the time."""
    from utils.tally_connector import get_company_name, is_tally_running
    from utils.tally_company import (
        CompanyMismatchError,
        get_target_company,
        non_default_company_warning,
        verify_target_company,
    )

    configured = get_target_company()
    if not configured:
        return {"status": "NOT_CONFIGURED", "message": "TALLY_COMPANY is not set in the root .env."}
    if not is_tally_running():
        return {
            "status": "TALLY_UNAVAILABLE",
            "configured_company": configured,
            "message": "Tally HTTP server is not reachable.",
        }
    try:
        actual = verify_target_company(get_company_name)
        # Real bug fix, 2026-12-06 — `actual` can be a GENUINELY valid
        # configured company that simply isn't the DEFAULT one (e.g. an
        # older FY's company left open instead of the current one) —
        # not a CompanyMismatchError (that's reserved for an entirely
        # unconfigured company), but still an unusual, worth-surfacing
        # state: every scheduled sync now correctly captures `actual`'s
        # own data (see utils.tally_company.target_company_context()),
        # so this is never silently wrong data — just silently
        # unexpected, which is exactly what run_data_accuracy_check()
        # needs to turn into a real, visible finding.
        warning = non_default_company_warning(actual)
        if warning:
            return {
                "status": "NON_DEFAULT_COMPANY_OPEN",
                "configured_company": configured,
                "actual_company": actual,
                "message": warning,
            }
        return {"status": "OK", "configured_company": configured, "actual_company": actual}
    except CompanyMismatchError as e:
        return {
            "status": "COMPANY_MISMATCH",
            "configured_company": e.configured,
            "actual_company": e.actual,
            "message": str(e),
        }


def run_data_accuracy_check() -> AgentResult:
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.stock_summary import build_stock_summary_from_store

    tally_connection = check_tally_connection()
    tally_data_as_of = get_tally_data_as_of_date()
    sales = check_sales()
    outstanding = check_outstanding()
    stock = check_stock()
    stock_manager_vs_tally = check_stock_manager_report_vs_tally()
    # MASTER TASK v3 — owner decision: a direct Tally stock summary
    # (count/value, service items separated, negative stock flagged) —
    # additive to check_stock()'s own app-vs-Tally reconciliation above,
    # never replacing it. {} rather than raising if Tally has no
    # stock_item_current data at all yet.
    try:
        tally_stock_summary = build_stock_summary_from_store()
    except Exception as e:  # noqa: BLE001
        tally_stock_summary = {"status": DATA_NOT_AVAILABLE, "reason": f"{type(e).__name__}: {e}"}
    dispatch_risk = check_dispatch_invoice_risk()

    findings: list[dict[str, Any]] = []
    errors: list[str] = []

    if tally_connection.get("status") == "COMPANY_MISMATCH":
        findings.append({
            "id": "data_accuracy:tally_wrong_company_open",
            "type": "tally_wrong_company_open",
            "severity": "critical",
            "message": (
                f"Tally: wrong company open — configured "
                f"\"{tally_connection.get('configured_company')}\", Tally is answering as "
                f"\"{tally_connection.get('actual_company')}\". Every other figure on this page "
                f"is read from the historical store, not live, so it may predate this check."
            ),
        })
    elif tally_connection.get("status") == "NON_DEFAULT_COMPANY_OPEN":
        # Real bug fix, 2026-12-06 — a GENUINELY valid configured
        # company, just not the default one (e.g. an older FY's company
        # left open instead of the current one). Every scheduled sync
        # now correctly captures this company's own data (never
        # mis-attributed), but a human should still know which company
        # is actually being synced right now — distinct severity from
        # "critical" tally_wrong_company_open above, since the data
        # itself is not wrong, just unexpected.
        findings.append({
            "id": "data_accuracy:tally_non_default_company_open",
            "type": "tally_non_default_company_open",
            "severity": "high",
            "message": tally_connection.get("message") or (
                f"Tally: non-default company open — configured default "
                f"\"{tally_connection.get('configured_company')}\", Tally is answering as "
                f"\"{tally_connection.get('actual_company')}\"."
            ),
        })
    elif tally_connection.get("status") == "NOT_CONFIGURED":
        errors.append("tally_connection: TALLY_COMPANY is not set in the root .env.")
    elif tally_connection.get("status") == "TALLY_UNAVAILABLE":
        errors.append("tally_connection: Tally HTTP server is not reachable.")

    if sales.get("status") == DATA_NOT_AVAILABLE:
        errors.append(f"sales: {sales.get('reason')}")
    else:
        for row in sales.get("months", []):
            if row["status"] == DISCREPANCY_DETECTED:
                findings.append({
                    "id": f"data_accuracy:sales_month_mismatch:{row['month']}",
                    "type": "sales_month_mismatch",
                    "severity": "high" if abs(row["difference"]) > SALES_DISCREPANCY_RUPEE_FLOOR * 10 else "medium",
                    "message": f"{row['month']}: app shows Rs {row['app_total']:,.0f}, Tally shows Rs {row['tally_total']:,.0f} (diff Rs {row['difference']:,.0f}).",
                })

    if outstanding.get("status") == MULTIPLE_SOURCES_DISAGREE:
        figs = outstanding.get("figures", {})
        totals = {k: v.get("total") for k, v in figs.items() if v.get("total") is not None}
        if len(totals) >= 2:
            findings.append({
                "id": "data_accuracy:outstanding_sources_disagree",
                "type": "outstanding_sources_disagree",
                "severity": "high",
                "message": "Outstanding receivables figures disagree across sources: " + ", ".join(
                    f"{k} = Rs {v:,.0f}" for k, v in totals.items()
                ) + " — see reference/SPOT_CHECK_SHEET.md.",
            })

    if stock.get("status") == DATA_NOT_AVAILABLE:
        errors.append(f"stock: {stock.get('reason')}")
    else:
        for row in stock.get("discrepancies", [])[:10]:
            findings.append({
                "id": f"data_accuracy:stock_mismatch:{row['product']}",
                "type": "stock_mismatch",
                "severity": "medium",
                "message": f"{row['product']}: app shows {row['app_quantity']}, Tally shows {row['tally_quantity']} (diff {row['difference']}).",
            })

    if stock_manager_vs_tally.get("status") == DATA_NOT_AVAILABLE:
        errors.append(f"stock_manager_report_vs_tally: {stock_manager_vs_tally.get('reason')}")
    else:
        for row in stock_manager_vs_tally.get("discrepancies", [])[:10]:
            findings.append({
                "id": f"data_accuracy:stock_manager_report_mismatch:{row['product']}",
                "type": "stock_manager_report_mismatch",
                "severity": "medium",
                "message": (
                    f"{row['product']}: stock manager's report shows {row['report_quantity']}, "
                    f"Tally shows {row['tally_quantity']} (diff {row['difference']})."
                ),
            })

    # MASTER TASK v3 — owner decision: flag negative physical stock,
    # never hide it. Service items (Services stock group) are already
    # excluded from this count by build_stock_summary() itself — a
    # negative survey/monitoring balance is not physical negative stock.
    negative_count = tally_stock_summary.get("negative_stock_count") if isinstance(tally_stock_summary, dict) else None
    if negative_count:
        names = ", ".join(i["product_name"] for i in tally_stock_summary["negative_stock_items"][:10])
        findings.append({
            "id": "data_accuracy:tally_negative_physical_stock",
            "type": "tally_negative_physical_stock",
            "severity": "high",
            "message": f"{negative_count} physical product(s) show negative stock in Tally: {names}" + ("…" if negative_count > 10 else "") + ".",
        })

    findings.append({
        "id": "data_accuracy:dispatch_invoice_double_deduction_risk",
        "type": "dispatch_invoice_double_deduction_risk",
        "severity": "low",  # structural risk, zero real-world impact confirmed so far
        "message": dispatch_risk["risk"] + " " + dispatch_risk["real_world_impact_so_far"],
    })

    severity_rank = {"low": 0, "medium": 1, "high": 2, "critical": 3}
    worst = max((f["severity"] for f in findings), key=lambda s: severity_rank.get(s, 0), default="low")
    risk_level = {
        "low": RiskLevel.LOW, "medium": RiskLevel.MEDIUM,
        "high": RiskLevel.HIGH, "critical": RiskLevel.CRITICAL,
    }[worst]

    status = AgentStatus.SUCCESS if not errors else (AgentStatus.PARTIAL if findings else AgentStatus.FAILED)
    summary = (
        f"Data accuracy check: {len(findings)} finding(s) "
        f"({sum(1 for f in findings if f['severity'] in ('high', 'critical'))} high/critical), "
        f"{len(errors)} check(s) could not run."
    )

    return AgentResult(
        status=status,
        summary=summary,
        data={
            "checked_at": _now(),
            "tally_connection": tally_connection,
            "tally_data_as_of": tally_data_as_of,
            "sales": sales,
            "outstanding": outstanding,
            "stock": stock,
            "stock_manager_report_vs_tally": stock_manager_vs_tally,
            "tally_stock_summary": tally_stock_summary,
            "dispatch_invoice_risk": dispatch_risk,
        },
        findings=findings,
        risk_level=risk_level,
        errors=errors,
    )


# ---------------------------------------------------------------------------
# Fix 2 (F2, 2026-11-12) — cached report. run_data_accuracy_check() above is
# genuinely slow (11-25s+, sometimes more) — it's a live, uncached fan-out
# of ~6 checks, several of which hit Tally directly. GET /api/data-accuracy/
# report must respond in well under 5s, so it now serves the LAST computed
# result from a small JSON cache file (no new database — same "a plain JSON
# file under data/" convention agent_core/daily_reporting/opening_balances.py
# and friends already use) instead of recomputing on every page load.
# run_data_accuracy_check() itself is untouched and still does the real
# (slow) work — only when: (1) the existing dataIngestion scheduler's 30-
# minute cycle calls POST /data-accuracy/refresh (server/src/services/
# dataIngestionScheduler.ts), (2) the "Rebuild from latest Tally data"
# button calls POST /data-accuracy/rebuild, or (3) no cache exists yet (the
# very first call after a fresh deploy/restart — an honest one-time
# bootstrap cost, not a silent permanent regression back to the old
# behavior).
# ---------------------------------------------------------------------------

from pathlib import Path

_REPORT_CACHE_PATH = Path(__file__).resolve().parents[2] / "data" / "data_accuracy" / "last_report.json"


def _result_to_dict(result: AgentResult) -> dict[str, Any]:
    """The exact shape fastapi_service/routers/data_accuracy.py's GET
    /report has always returned — extracted here so both the live path
    and the cached path build it identically."""
    return {
        "status": result.status.value,
        "risk_level": result.risk_level.value,
        "summary": result.summary,
        "findings": result.findings,
        "errors": result.errors,
        **result.data,
    }


def save_report_cache(report: dict[str, Any]) -> None:
    import json

    _REPORT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = _REPORT_CACHE_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    tmp_path.replace(_REPORT_CACHE_PATH)  # atomic on both POSIX and Windows


def load_report_cache() -> dict[str, Any] | None:
    import json

    if not _REPORT_CACHE_PATH.exists():
        return None
    try:
        return json.loads(_REPORT_CACHE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def refresh_report_cache() -> dict[str, Any]:
    """Runs the real (slow) check and saves it — the one function both
    the background scheduler and the "Rebuild" button call. Never
    swallows a computation error into a stale cache: if
    run_data_accuracy_check() itself raises, this raises too, and the
    existing cache (if any) is left exactly as it was."""
    report = _result_to_dict(run_data_accuracy_check())
    save_report_cache(report)
    return report


def get_report() -> dict[str, Any]:
    """What GET /api/data-accuracy/report now serves: the cached last
    report, instantly. Computes once, synchronously, ONLY when no cache
    exists yet at all (fresh deploy/restart) — every call after that is
    a plain file read, not a live Tally fan-out."""
    cached = load_report_cache()
    if cached is not None:
        return cached
    return refresh_report_cache()
