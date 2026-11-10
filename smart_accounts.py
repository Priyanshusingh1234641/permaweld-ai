"""
Permaweld Smart Accounts Agent — Complete Finance Intelligence
Calculates: P&L, Cash Flow, GST, Outstanding, OD, Salary, Working Capital
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
import os
import glob
import json
from datetime import datetime

# ── File Paths ────────────────────────────────────────────────
BILLING_DIR      = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts"
BILLING_FILE     = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"
OUTSTANDING_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\outstanding_data.xlsx"
SALES_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"
STOCK_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_data.xlsx"
OD_FILE          = r"C:\Users\rajpu\Desktop\permaweld_ai\data\od_settings.json"

MONTH_SHEETS = ["April ", "May", "June", "Jul", "Aug", "Sep",
                "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
MONTH_DISPLAY = {
    "April ": "April", "May": "May", "June": "June", "Jul": "July",
    "Aug": "August", "Sep": "September", "Oct": "October",
    "Nov": "November", "Dec": "December", "Jan": "January",
    "Feb": "February", "Mar": "March"
}

# ── CACHES ────────────────────────────────────────────────────
_billing_cache     = None
_outstanding_cache = None
_sales_cache       = None


def reset_billing_cache() -> None:
    """Phase 56 — `_billing_cache` had no invalidation path at all (once
    populated, only a process restart could clear it). Called by
    fastapi_service.services.data_ingestion.refresh_source() only after
    billing_data.xlsx has already been re-validated successfully — never
    on a failed/malformed refresh, so a bad reload can never replace this
    module's own valid cached data (Section 2's "preserve the current
    cache when a source refresh fails" is satisfied structurally by the
    caller only ever invoking this on the success path, not by any logic
    in this function itself)."""
    global _billing_cache
    _billing_cache = None


def reset_outstanding_cache() -> None:
    """Phase 56 — see reset_billing_cache() above; same defect, same fix,
    scoped to outstanding_data.xlsx only (never clears billing/sales)."""
    global _outstanding_cache
    _outstanding_cache = None


def reset_sales_cache() -> None:
    """Phase 56 — see reset_billing_cache() above; same defect, same fix,
    scoped to sales_data.xlsx only (never clears billing/outstanding)."""
    global _sales_cache
    _sales_cache = None


def _dedup(df):
    """Remove duplicate columns"""
    if df is None or df.empty:
        return df
    return df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)


# ════════════════════════════════════════════════════════════
# DATA LOADERS
# ════════════════════════════════════════════════════════════

def _get_all_billing_files() -> list:
    files = []
    if os.path.exists(BILLING_FILE):
        files.append(BILLING_FILE)
    for f in sorted(glob.glob(os.path.join(BILLING_DIR, "billing_data*.xlsx"))):
        if f != BILLING_FILE and f not in files:
            files.append(f)
    return files


def _get_year_tag(filepath: str) -> str:
    fname = os.path.basename(filepath)
    for y in ["2022-23","2023-24","2024-25","2025-26","2026-27"]:
        if y in fname: return y
    return "2025-26"


def load_all_billing(year: str = None) -> pd.DataFrame:
    global _billing_cache
    if _billing_cache is not None and not year:
        return _billing_cache

    files    = _get_all_billing_files()
    all_data = []

    for filepath in files:
        if not os.path.exists(filepath): continue
        try:
            xl       = pd.ExcelFile(filepath)
            year_tag = _get_year_tag(filepath)
            fname    = os.path.basename(filepath)

            for month in MONTH_SHEETS:
                sheet = next((s for s in xl.sheet_names
                              if month.lower().strip() in s.lower().strip()), None)
                if not sheet: continue
                try:
                    raw = xl.parse(sheet, header=None)
                    header_row = 0
                    for i, row in raw.iterrows():
                        if any("company" in str(v).lower() for v in row.values):
                            header_row = i; break
                    df = xl.parse(sheet, header=header_row)
                    df = df.dropna(how="all")
                    df.columns = [str(c).strip() for c in df.columns]
                    # Fix duplicate columns immediately
                    df = _dedup(df)

                    col_map = {}
                    for col in df.columns:
                        c = col.strip().lower()
                        if c == "company":                col_map[col] = "client_name"
                        elif c == "po no.":               col_map[col] = "po_number"
                        elif c == "centre":               col_map[col] = "centre"
                        elif c == "invoice no.":          col_map[col] = "invoice_no"
                        elif c == "date":                 col_map[col] = "invoice_date"
                        elif c == "amount [without tax]": col_map[col] = "amount"
                        elif c == "type of service":      col_map[col] = "product"
                        elif c == "job executed by":      col_map[col] = "assigned_to"
                        elif c == "no. of days":          col_map[col] = "job_days"
                        elif c == "payment status":       col_map[col] = "payment_status"
                        elif c == "from":                 col_map[col] = "job_from"
                        elif c == "to":                   col_map[col] = "job_to"

                    df = df.rename(columns=col_map)
                    df = _dedup(df)  # dedup after rename too
                    df["month"]       = MONTH_DISPLAY.get(month, month.strip())
                    df["year"]        = year_tag
                    df["source_file"] = fname

                    if "client_name" in df.columns:
                        df = df[df["client_name"].notna()]
                        df = df[~df["client_name"].astype(str).str.strip().str.lower().str.match(
                            r"total|billing|details|sl\.no|company|nan|refinery|^$"
                        )]

                    if "amount" in df.columns:
                        df["amount"] = pd.to_numeric(
                            df["amount"].astype(str).str.replace(",","").str.replace("₹",""),
                            errors="coerce").fillna(0)

                    if not df.empty:
                        all_data.append(df)
                except: pass
        except: pass

    if not all_data:
        return pd.DataFrame()

    combined = pd.concat(all_data, ignore_index=True)
    combined = _dedup(combined)

    if year and "year" in combined.columns:
        combined = combined[combined["year"] == year]

    # Normalize payment status
    if "payment_status" in combined.columns:
        def norm(x):
            x = str(x).strip().lower()
            if x in ["received","paid","yes","r","p"]: return "paid"
            if x in ["partial","part"]:                return "partial"
            return "pending"
        combined["payment_status"] = combined["payment_status"].apply(norm)

    # Derived columns
    combined["payment_received"]   = combined.apply(
        lambda r: r["amount"] if r.get("payment_status") == "paid"
        else r["amount"] * 0.5 if r.get("payment_status") == "partial" else 0, axis=1)
    combined["outstanding_amount"] = combined["amount"] - combined["payment_received"]

    if not year:
        _billing_cache = combined
    return combined


def load_outstanding() -> pd.DataFrame:
    """Per-bill outstanding (client_name, pending_amount, due_date, the
    six ageing buckets) — the shape `classify_client_risk()`,
    `cash_visibility.py`, and every other real consumer of this function
    already expects.

    Real bug found and fixed 2026-11-10 (Collections Agent audit):
    `OUTSTANDING_FILE` was archived on 2026-11-05
    (`data/_archive_excel/2026-11-05/desk3_accounts/outstanding_data.xlsx`)
    — every caller of this function has been silently getting an empty
    DataFrame ever since, with no error and no "not available" signal,
    which `classify_client_risk([])` and friends then read as "zero risk
    everywhere" (confirmed: this is why the Collections Agent returned
    zero drafts). Now tries Tally first — `_load_outstanding_from_tally()`
    below, same column shape, built from the real per-bill "outstanding"
    records (Tally's own "Bills Receivable" report, via
    agent_core.tally_history.outstanding_rollup — real data where that
    report returns anything; empty, honestly, where it doesn't).
    `DATA_SOURCE=excel` (explicit opt-in, never automatic) still runs the
    original Excel path for a future owner-directed rollback.

    `agent_core/data_accuracy/service.py::check_outstanding()` deliberately
    calls `_load_outstanding_from_excel()` directly, not this function —
    same precedent as `check_sales()`'s own `_load_all_years_from_excel()`
    call; that check exists specifically to compare the app's own (now
    honestly empty, since Excel is archived) figure against Tally's.

    Caching: `_outstanding_cache` is the one shared cache `reset_
    outstanding_cache()` clears, regardless of which path (Tally or
    Excel) actually filled it — a real bug caught by this file's own
    test_phase56_cache_consistency.py suite: the first version of this
    fix tried Tally and returned its result directly without ever
    setting `_outstanding_cache`, so the cache-reset contract those
    tests already pin down silently broke for the Tally path."""
    global _outstanding_cache
    if _outstanding_cache is not None:
        return _outstanding_cache

    from utils.data_source_mode import is_tally_only

    tally_df = _load_outstanding_from_tally()
    if not tally_df.empty:
        _outstanding_cache = tally_df
        return tally_df
    if is_tally_only():
        return pd.DataFrame()
    return _load_outstanding_from_excel()


def _load_outstanding_from_tally() -> pd.DataFrame:
    """Same shape as `_load_outstanding_from_excel()`'s real output:
    one row per BILL, `client_name`/`pending_amount`/`due_date`/
    `overdue_days`/`ref_no` plus exactly one populated ageing-bucket
    column — reuses the exact bucket/aging-category logic `agent_core.
    tally_history.outstanding_rollup` already built and tested for this
    same shape (never re-derived). Real, but genuinely partial: Tally's
    "Bills Receivable" report returns real data for some companies
    (confirmed: 84 real bills) and a bare empty envelope for others —
    an empty result here is honest, not a bug, and `load_outstanding()`
    above falls back to Excel (if not Tally-only) or returns empty."""
    from agent_core.tally_history.outstanding_rollup import _aging_category, _bucket_for
    from agent_core.tally_history.store import get_tally_historical_store

    records = get_tally_historical_store().list_all("outstanding")
    if not records:
        return pd.DataFrame()

    rows = []
    for rec in records:
        d = rec.get("data") or {}
        pending = float(d.get("pending") or 0)
        overdue_days = int(d.get("overdue_days") or 0)
        bucket_name = _bucket_for(overdue_days)
        row = {
            "client_name": str(d.get("party") or "").strip(),
            "pending_amount": pending,
            "ref_no": d.get("ref_no"),
            "overdue_days": max(0, overdue_days),
            "canonical_customer_id": d.get("canonical_customer_id"),
        }
        due_date = d.get("due_date")
        row["due_date"] = pd.to_datetime(due_date, errors="coerce") if due_date else pd.NaT
        for name in ("days_0_30", "days_30_60", "days_60_90", "days_90_180", "days_180_360", "days_360_plus"):
            row[name] = pending if name == bucket_name else 0.0
        row["aging_category"] = _aging_category({bucket_name: pending})
        rows.append(row)

    df = pd.DataFrame(rows)
    df = df[df["client_name"] != ""]
    return df.reset_index(drop=True)


def _load_outstanding_from_excel() -> pd.DataFrame:
    global _outstanding_cache
    if _outstanding_cache is not None:
        return _outstanding_cache

    if not os.path.exists(OUTSTANDING_FILE):
        return pd.DataFrame()
    try:
        xl = pd.ExcelFile(OUTSTANDING_FILE)
        sheet = next((s for s in xl.sheet_names
                      if "bills receivable" in s.lower() or "outstanding" in s.lower()),
                     xl.sheet_names[0])
        df = xl.parse(sheet, header=0)
        df = df.dropna(how="all")
        df.columns = [str(c).strip() for c in df.columns]

        # ── FIX: Remove duplicate columns before any processing ──
        df = _dedup(df)

        col_map = {}
        for col in df.columns:
            c = col.strip().lower()
            if "party" in c or ("name" in c and "party" in c):
                col_map[col] = "client_name"
            elif "pending" in c:              col_map[col] = "pending_amount"
            elif "due date" in c:             col_map[col] = "due_date"
            elif c == "date":                 col_map[col] = "bill_date"
            elif "ref" in c:                  col_map[col] = "ref_no"
            elif "po" in c and "date" not in c: col_map[col] = "po_no"
            elif "<30" in c or "0-30" in c or "(<30" in c or "< 30" in c:    col_map[col] = "days_0_30"
            elif "30-60" in c or "30 to 60" in c:             col_map[col] = "days_30_60"
            elif "60-90" in c or "60 to 90" in c:             col_map[col] = "days_60_90"
            elif "90-180" in c or "90 to 180" in c:           col_map[col] = "days_90_180"
            elif "180-360" in c or "180 to 360" in c:         col_map[col] = "days_180_360"
            elif ">360" in c or "360" in c:                   col_map[col] = "days_360_plus"

        df = df.rename(columns=col_map)
        df = _dedup(df)  # dedup after rename

        if "pending_amount" in df.columns:
            df["pending_amount"] = pd.to_numeric(
                df["pending_amount"].astype(str).str.replace(",","").str.replace("₹",""),
                errors="coerce").fillna(0)
            df = df[df["pending_amount"] > 0]

        # Numeric cols
        for col in ["days_0_30","days_30_60","days_60_90",
                    "days_90_180","days_180_360","days_360_plus"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        # Dates
        if "bill_date" in df.columns:
            df["bill_date"] = pd.to_datetime(df["bill_date"], errors="coerce")
        if "due_date" in df.columns:
            df["due_date"] = pd.to_datetime(df["due_date"], errors="coerce")

        # Overdue days
        today = pd.Timestamp.now()
        if "due_date" in df.columns:
            df["overdue_days"] = (today - df["due_date"]).dt.days.fillna(0).clip(lower=0)

        # Remove header rows
        if "client_name" in df.columns:
            df = df[df["client_name"].notna()]
            df = df[~df["client_name"].astype(str).str.lower().str.contains(
                "party|name|nan|total|sl.no|^$", na=False, regex=True)]

        df = df.reset_index(drop=True)
        _outstanding_cache = df
        return df

    except Exception as e:
        print(f"Outstanding load error: {e}")
        return pd.DataFrame()


def load_sales_data(year: str = None) -> pd.DataFrame:
    global _sales_cache
    if _sales_cache is not None and not year:
        return _sales_cache

    if not os.path.exists(SALES_FILE):
        return pd.DataFrame()
    try:
        xl     = pd.ExcelFile(SALES_FILE)
        frames = []
        for sheet in xl.sheet_names:
            sl = sheet.lower()
            if not any(k in sl for k in ["sales","register","2022","2023","2024","2025","2026"]):
                continue
            try:
                df = xl.parse(sheet, header=3)
                df = df.dropna(how="all")
                df.columns = [str(c).strip() for c in df.columns]
                df = _dedup(df)
                col_map = {}
                for col in df.columns:
                    c = col.lower().strip()
                    if c == "client name":   col_map[col] = "client_name"
                    elif c == "consignee":   col_map[col] = "product"
                    elif c in ["gross total","value","amount"]: col_map[col] = "gross_total"
                    elif c == "date":        col_map[col] = "date"
                    elif c == "quantity":    col_map[col] = "quantity"
                    elif c == "rate":        col_map[col] = "rate"
                df = df.rename(columns=col_map)
                df = _dedup(df)
                if "gross_total" in df.columns:
                    df["gross_total"] = pd.to_numeric(
                        df["gross_total"].astype(str).str.replace(",",""),
                        errors="coerce").fillna(0)
                if "date" in df.columns:
                    df["date"] = pd.to_datetime(df["date"], errors="coerce")
                df["sheet"] = sheet
                frames.append(df)
            except: pass

        if not frames: return pd.DataFrame()
        combined = pd.concat(frames, ignore_index=True)
        combined = _dedup(combined)
        if not year: _sales_cache = combined
        return combined
    except Exception as e:
        print(f"Sales load error: {e}")
        return pd.DataFrame()


def _get_od_settings() -> dict:
    try:
        if os.path.exists(OD_FILE):
            with open(OD_FILE) as f:
                return json.load(f)
    except: pass
    return {"od_limit": 2500000, "bank": "SBI", "rate": 12.5}


# ════════════════════════════════════════════════════════════
# CALCULATIONS
# ════════════════════════════════════════════════════════════

def _fiscal_year_bounds(year: str) -> tuple[str, str]:
    """"2025-26" -> ("2025-04-01", "2026-03-31") — same April-March fiscal
    convention utils/sales_loader.py's own _fiscal_year_string() uses."""
    start_yr = int(str(year).split("-")[0])
    return f"{start_yr}-04-01", f"{start_yr + 1}-03-31"


def _stock_movement_note(from_date: str, to_date: str) -> dict | None:
    """Owner decision (2026-11-05) — STEP 3. Tally's own P&L "Closing
    Stock" line was confirmed NOT to respect the requested period end
    date (it returns the same value regardless of SVTODATE — see
    tally_mcp.get_stock_summary_total_value()'s own docstring for the
    live confirmation), which silently zeroes the real stock-movement
    contribution to Cost of Sales for a YTD-style period. This computes
    the one thing that CAN be reliably date-scoped (the plain "Stock
    Summary" report, confirmed date-correct) — the opening-of-period vs
    closing-of-period stock value — purely as an honest, separate
    FOR-ACCOUNTANT-REVIEW annotation. Never folded into net_profit or
    any other P&L figure here; the P&L stays exactly what Tally itself
    reports, status "PROVISIONAL", for the accountant to reconcile.

    `from_date`/`to_date` are the SAME period calculate_pl() is reporting
    on; the "opening" comparison point is the day before `from_date`
    (the prior period's own close) — not a hardcoded date — so this
    stays correct for any period, not just the one this was discovered
    against. Returns None if Tally has no stock data for either date
    (never fabricates a number)."""
    from datetime import date as _date, timedelta as _timedelta

    import tally_mcp

    period_start = _date.fromisoformat(from_date)
    prior_period_end = period_start - _timedelta(days=1)
    opening = tally_mcp.get_stock_summary_total_value(
        prior_period_end.replace(month=4, day=1).isoformat() if prior_period_end.month >= 4
        else prior_period_end.replace(year=prior_period_end.year - 1, month=4, day=1).isoformat(),
        prior_period_end.isoformat(),
    )
    closing = tally_mcp.get_stock_summary_total_value(from_date, to_date)
    if opening.get("status") != "success" or closing.get("status") != "success":
        return None

    opening_value = opening["total_value"]
    closing_value = closing["total_value"]
    stock_drawn_down = opening_value - closing_value  # positive = stock value fell over the period
    return {
        "label": "FOR ACCOUNTANT REVIEW — not an official profit figure",
        "opening_stock_date": prior_period_end.isoformat(),
        "opening_stock_value": opening_value,
        "closing_stock_date": to_date,
        "closing_stock_value": closing_value,
        "stock_value_change": -stock_drawn_down,  # signed: negative = stock value fell
        "note": (
            f"Tally's own Stock Summary report (reliably date-scoped, unlike the P&L's "
            f"'Closing Stock' line — see reference/TALLY_ONLY_MODE_PROGRESS.md) shows stock-in-hand "
            f"fell from Rs {opening_value:,.2f} on {prior_period_end.isoformat()} to Rs {closing_value:,.2f} "
            f"on {to_date} — a change of Rs {stock_drawn_down:,.2f} that is NOT reflected in Tally's own "
            f"P&L for this period (its 'Opening Stock' and 'Closing Stock' lines are reported as "
            f"identical, which they should not be). If so, YTD net profit as shown is likely "
            f"overstated by approximately this amount — needs the accountant's confirmation, never "
            f"treated as official until then."
        ) if stock_drawn_down > 0 else (
            f"Tally's own Stock Summary report shows stock-in-hand rose from Rs {opening_value:,.2f} on "
            f"{prior_period_end.isoformat()} to Rs {closing_value:,.2f} on {to_date} — a change of "
            f"Rs {-stock_drawn_down:,.2f} not reflected in Tally's P&L for this period. Needs the "
            f"accountant's confirmation."
        ),
    }


def _real_pl_from_tally(year: str = None) -> dict | None:
    """Owner decision (2026-11-05) — Tally-only mode. Real figures read
    directly from Tally's own P&L report (tally_mcp.get_profit_loss(),
    Fix 4) — never a separate calculation. `year` is a "2025-26"-style
    fiscal year string (defaults to the current fiscal-year-to-date);
    returns None if Tally has no usable P&L data for that period (never
    fabricates one)."""
    from datetime import date as _date

    import tally_mcp

    if year:
        from_date, to_date = _fiscal_year_bounds(year)
        period_label = year
    else:
        today = _date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        from_date = f"{fy_start_year}-04-01"
        to_date = today.strftime("%Y-%m-%d")
        period_label = f"{fy_start_year}-{str(fy_start_year + 1)[-2:]}"

    result = tally_mcp.get_profit_loss(from_date, to_date)
    if result.get("status") != "success" or result.get("sales") is None or result.get("cost_of_sales") is None:
        return None

    total_rev = result["sales"]
    gross_profit = result["gross_profit"]
    indirect_income = result.get("indirect_income") or 0.0
    indirect_expenses = abs(result.get("indirect_expenses") or 0.0)
    tax = abs(result.get("tax_expenses") or 0.0)
    net_profit = result["net_profit"]
    ebitda = gross_profit + indirect_income - indirect_expenses  # Tally has no separate interest/depreciation line to exclude

    # MASTER TASK v3, Item 7 (2026-11-10) — provisional -> final switch.
    # reference/pnl_confirmation.json is the one owner-editable setting;
    # a confirmation is per-period (this exact fiscal year), never
    # global — every other period stays PROVISIONAL regardless of this
    # one's status. See agent_core/config/pnl_confirmation.py.
    from agent_core.config.pnl_confirmation import get_pnl_confirmation

    confirmation = get_pnl_confirmation(period_label)
    status = "ACCOUNTANT_CONFIRMED" if confirmation else "PROVISIONAL"

    return {
        "status": status,
        "period": period_label,
        "pnl_confirmation": confirmation,  # None unless this exact period is accountant-confirmed
        "data_source": "tally",
        "period_from": from_date,
        "period_to": to_date,
        "total_revenue":     total_rev,
        "billing_revenue":   None,  # no Tally equivalent — see reference/TALLY_ONLY_MODE_PROGRESS.md
        "sales_revenue":     total_rev,
        "total_collected":   None,
        "total_outstanding": None,
        "cogs":              abs(result["cost_of_sales"]),
        "gross_profit":      gross_profit,
        "gp_margin":         (gross_profit / total_rev * 100) if total_rev else 0,
        # Tally reports ONE lump "Indirect Expenses" figure, never broken
        # into salary/rent/admin/travel — reporting a guessed split on
        # top of a real total would be worse than the real total alone.
        "salaries_est":      None,
        "rent_est":          None,
        "admin_est":         None,
        "travel_expenses":   None,
        "total_opex":        indirect_expenses,
        "ebitda":            ebitda,
        "ebitda_margin":     (ebitda / total_rev * 100) if total_rev else 0,
        "tax_est":           tax,
        "net_profit":        net_profit,
        "np_margin":         (net_profit / total_rev * 100) if total_rev else 0,
        "monthly_revenue":   {},
        "total_invoices":    None,
        "emp_count":         None,
        "rev_per_emp":       None,
        "collection_pct":    None,
        "indirect_income":   indirect_income,
        "categories":        result.get("categories", []),
        # Owner decision (2026-11-05) — STEP 3: a separate, clearly-labeled
        # annotation (never mixed into net_profit) — see
        # _stock_movement_note()'s own docstring. None if Tally's Stock
        # Summary report has no data for either boundary date.
        "stock_movement_note": _stock_movement_note(from_date, to_date),
    }


def calculate_pl(year: str = None) -> dict:
    # Owner decision (2026-11-05) — Tally-only mode. Real Tally P&L is
    # tried first; DATA_SOURCE=excel (explicit opt-in only, never
    # automatic) or Tally genuinely having no P&L data for the period
    # falls back to the old heuristic ESTIMATE below — which stays
    # explicitly labeled as an estimate (never silently presented as
    # real), per the task's "no silent fallback" instruction.
    from utils.data_source_mode import is_tally_only

    if is_tally_only():
        real = _real_pl_from_tally(year)
        if real is not None:
            return real

    df    = load_all_billing(year=year)
    sales = load_sales_data(year=year)

    billing_rev = df["amount"].sum() if not df.empty and "amount" in df.columns else 0
    sales_rev   = sales["gross_total"].sum() if not sales.empty and "gross_total" in sales.columns else 0
    total_rev   = max(billing_rev, sales_rev)

    total_rec = df["payment_received"].sum() if not df.empty and "payment_received" in df.columns else 0
    total_out = df["outstanding_amount"].sum() if not df.empty and "outstanding_amount" in df.columns else 0

    cogs          = total_rev * 0.55
    gross_profit  = total_rev - cogs
    gp_margin     = (gross_profit / total_rev * 100) if total_rev > 0 else 0

    salaries_est  = total_rev * 0.08
    rent_est      = 180000
    admin_est     = total_rev * 0.02
    travel_exp    = df["amount"].sum() * 0.01 if not df.empty and "amount" in df.columns else 0
    total_opex    = salaries_est + rent_est + admin_est + travel_exp

    ebitda        = gross_profit - total_opex
    ebitda_margin = (ebitda / total_rev * 100) if total_rev > 0 else 0

    tax_est    = max(ebitda * 0.25, 0)
    net_profit = ebitda - tax_est
    np_margin  = (net_profit / total_rev * 100) if total_rev > 0 else 0

    monthly_rev = {}
    if not df.empty and "month" in df.columns and "amount" in df.columns:
        for month, grp in df.groupby("month"):
            monthly_rev[month] = grp["amount"].sum()

    emp_count   = len(df["assigned_to"].dropna().unique()) if not df.empty and "assigned_to" in df.columns else 8
    rev_per_emp = total_rev / max(emp_count, 1)

    return {
        "status":            "ESTIMATED_FALLBACK",  # never real accounting data — see docstring above
        "data_source":       "heuristic_estimate",
        "total_revenue":     total_rev,
        "billing_revenue":   billing_rev,
        "sales_revenue":     sales_rev,
        "total_collected":   total_rec,
        "total_outstanding": total_out,
        "cogs":              cogs,
        "gross_profit":      gross_profit,
        "gp_margin":         gp_margin,
        "salaries_est":      salaries_est,
        "rent_est":          rent_est,
        "admin_est":         admin_est,
        "travel_expenses":   travel_exp,
        "total_opex":        total_opex,
        "ebitda":            ebitda,
        "ebitda_margin":     ebitda_margin,
        "tax_est":           tax_est,
        "net_profit":        net_profit,
        "np_margin":         np_margin,
        "monthly_revenue":   monthly_rev,
        "total_invoices":    len(df) if not df.empty else 0,
        "emp_count":         emp_count,
        "rev_per_emp":       rev_per_emp,
        "collection_pct":    (total_rec / total_rev * 100) if total_rev > 0 else 0,
    }


def calculate_working_capital() -> dict:
    df     = load_all_billing()
    out_df = load_outstanding()
    od_cfg = _get_od_settings()

    total_rev   = df["amount"].sum() if not df.empty and "amount" in df.columns else 0
    receivables = df["outstanding_amount"].sum() if not df.empty and "outstanding_amount" in df.columns else 0
    od_limit    = od_cfg.get("od_limit", 2500000)
    usd_rate    = 96.13

    stock_value = 0
    try:
        xl = pd.ExcelFile(STOCK_FILE)
        df_stk = xl.parse(xl.sheet_names[0], header=1)
        df_stk = df_stk.dropna(how="all")
        df_stk = _dedup(df_stk)
        for col in df_stk.columns:
            if "balance" in str(col).lower() or "bal" in str(col).lower():
                stock_value = pd.to_numeric(df_stk[col], errors="coerce").fillna(0).sum() * 5000
                break
    except: pass
    if stock_value == 0:
        stock_value = total_rev * 0.15

    payables_est = total_rev * 0.20
    net_wc       = stock_value + receivables - payables_est

    daily_rev          = total_rev / 365 if total_rev > 0 else 1
    dso_days           = receivables / daily_rev
    inventory_turnover = total_rev / stock_value if stock_value > 0 else 0
    days_inventory     = 365 / inventory_turnover if inventory_turnover > 0 else 0
    cash_conversion    = days_inventory + dso_days - 45

    import_capital_usd = stock_value / usd_rate * 0.60
    import_capital_inr = import_capital_usd * usd_rate

    return {
        "stock_value":           stock_value,
        "receivables":           receivables,
        "payables_est":          payables_est,
        "net_working_capital":   net_wc,
        "od_limit":              od_limit,
        "od_used":               receivables,
        "od_free":               max(od_limit - receivables, 0),
        "dso_days":              dso_days,
        "inventory_turnover":    inventory_turnover,
        "days_inventory":        days_inventory,
        "cash_conversion_cycle": cash_conversion,
        "import_capital_usd":    import_capital_usd,
        "import_capital_inr":    import_capital_inr,
        "usd_rate":              usd_rate,
    }


def calculate_gst_analysis(year: str = None) -> dict:
    df = load_all_billing(year=year)
    if df.empty:
        return {"total_revenue":0,"karnataka_rev":0,"other_state_rev":0,
                "cgst":0,"sgst":0,"igst":0,"total_gst":0,"monthly_gst":{},"effective_rate":0}

    total_rev = df["amount"].sum() if "amount" in df.columns else 0

    karnataka_rev = 0
    other_rev     = 0
    if "centre" in df.columns:
        karnataka_keywords = ["bangalore","bengaluru","mysore","hubli","mangalore",
                               "karnataka","tumkur","belgaum","bidar","hassan"]
        for _, row in df.iterrows():
            centre = str(row.get("centre","")).lower()
            if any(k in centre for k in karnataka_keywords):
                karnataka_rev += row.get("amount", 0)
            else:
                other_rev += row.get("amount", 0)
    else:
        karnataka_rev = total_rev * 0.40
        other_rev     = total_rev * 0.60

    cgst  = karnataka_rev * 0.09
    sgst  = karnataka_rev * 0.09
    igst  = other_rev * 0.18
    total = cgst + sgst + igst

    monthly_gst = {}
    if "month" in df.columns and "amount" in df.columns:
        for month, grp in df.groupby("month"):
            monthly_gst[month] = grp["amount"].sum() * 0.18

    return {
        "total_revenue":   total_rev,
        "karnataka_rev":   karnataka_rev,
        "other_state_rev": other_rev,
        "cgst":            cgst,
        "sgst":            sgst,
        "igst":            igst,
        "total_gst":       total,
        "monthly_gst":     monthly_gst,
        "effective_rate":  (total / total_rev * 100) if total_rev > 0 else 0,
    }


def calculate_salary_analysis() -> dict:
    df = load_all_billing()

    employees = []
    if not df.empty and "assigned_to" in df.columns:
        employees = df["assigned_to"].dropna().unique().tolist()
        employees = [e for e in employees if str(e).strip() and str(e).lower() != "nan"]

    salary_structure = {
        "Field Engineers": {"count": max(len(employees), 4), "avg_salary": 35000},
        "Sales":           {"count": 4,  "avg_salary": 30000},
        "Accounts/Admin":  {"count": 2,  "avg_salary": 25000},
        "Management":      {"count": 2,  "avg_salary": 75000},
    }

    emp_count      = sum(v["count"] for v in salary_structure.values())
    monthly_salary = sum(v["count"] * v["avg_salary"] for v in salary_structure.values())
    monthly_pf     = monthly_salary * 0.12
    monthly_esi    = monthly_salary * 0.0325
    monthly_total  = monthly_salary + monthly_pf + monthly_esi
    annual_ctc     = monthly_total * 12

    bill_df    = load_all_billing()
    total_rev  = bill_df["amount"].sum() if not bill_df.empty and "amount" in bill_df.columns else 1
    sal_pct    = (monthly_salary * 12 / total_rev * 100) if total_rev > 0 else 0

    return {
        "emp_count":             emp_count,
        "monthly_salary":        monthly_salary,
        "monthly_pf":            monthly_pf,
        "monthly_esi":           monthly_esi,
        "monthly_total_ctc":     monthly_total,
        "total_annual_ctc":      annual_ctc,
        "salary_pct_revenue":    sal_pct,
        "salary_structure":      salary_structure,
        "employees_identified":  employees[:12],
    }


# MASTER TASK v3 — owner decision (2026-11-04): ledger-level Tally data
# ("Permaweld Private Limited (from 1-Apr-24)", data up to 2025-07-23) is
# now the primary outstanding source. Isolated behind this one function
# so calculate_outstanding_analysis() below never imports agent_core
# itself at module scope — this file is imported very early by many
# scripts, before agent_core's own dependencies are guaranteed set up.
def _tally_ledger_level_outstanding() -> list[dict]:
    try:
        from agent_core.tally_history.outstanding_rollup import build_ledger_level_outstanding_from_store
        return build_ledger_level_outstanding_from_store(parent="Sundry Debtors")
    except Exception:
        return []


# Owner decision (2026-11-05) — STEP 2 verification found that summing
# ledger_outstanding rows does not reliably tie back to Tally's own
# Balance Sheet (chart-of-accounts sub-group nesting + a Dr/Cr polarity
# issue in Tally's $ClosingBalance field both found; even after fixing
# the first and understanding the second, a residual, unexplained gap
# remained — see reference/TALLY_ONLY_MODE_PROGRESS.md). Owner's explicit
# direction: the authoritative total MUST come directly from Tally's own
# Balance Sheet report (tally_mcp.get_balance_sheet_group_totals(),
# Dr/Cr exactly as Tally reports it) — never rebuilt from individual
# ledgers. Ledger-level data (_tally_ledger_level_outstanding() above)
# stays for party-wise detail only (top_outstanding), never the total.
def _tally_group_outstanding_total(group_name: str) -> float | None:
    try:
        import tally_mcp
        from datetime import date as _date

        today = _date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        from_date = f"{fy_start_year}-04-01"
        to_date = today.strftime("%Y-%m-%d")
        result = tally_mcp.get_balance_sheet_group_totals(from_date, to_date)
        if result.get("status") != "success":
            return None
        group = result.get("groups", {}).get(group_name)
        return group["amount"] if group else None
    except Exception:
        return None


# MASTER TASK v3 — multi-company fix. Company 2's "Bills Receivable"
# report genuinely works (confirmed live: 84 real bills, unlike company
# 1's bare empty envelope) — bill-wise ageing is REAL data now, not the
# universally-unavailable case the original single-company switch
# assumed. Kept structurally separate from the ledger-level total/
# aging fields below rather than replacing them: bill-wise only covers
# debtors with bill-wise tracking enabled in Tally (a real subset,
# confirmed smaller than the full ledger-level total — ~Rs 20.0L vs
# ~Rs 2.2Cr), so its bucket sums would NOT reconcile with total_
# outstanding (the ledger-level figure) if forced into the same
# "aging" field — that would silently break the existing "every rupee
# in exactly one bucket" invariant other code already relies on.
def _tally_bill_wise_outstanding() -> list[dict]:
    try:
        from agent_core.tally_history.outstanding_rollup import build_outstanding_rollup_from_store
        return build_outstanding_rollup_from_store()
    except Exception:
        return []


def calculate_outstanding_analysis() -> dict:
    od_cfg = _get_od_settings()
    od_limit = od_cfg.get("od_limit", 2500000)

    # MASTER TASK v3 — owner decision (2026-11-04): ledger-level Tally
    # data is now the PRIMARY source for total_outstanding/top_outstanding
    # — bill-wise ageing (what "aging"/"critical_amount"/"critical_count"
    # below used to mean) is explicitly NOT available from Tally in this
    # environment (its "Bills Receivable" report returns a bare empty
    # envelope, confirmed repeatedly this session) — reported honestly as
    # unavailable (empty aging dict, same "no data" convention this
    # function already used when the Excel source was empty) rather than
    # silently substituted with stale Excel ageing that would no longer
    # sum to the new total. Falls back to the Excel path below only if
    # Tally has no ledger_outstanding data at all (e.g. never synced).
    tally_rows = _tally_ledger_level_outstanding()
    group_total = _tally_group_outstanding_total("Sundry Debtors")
    if tally_rows or group_total is not None:
        ledger_level_sum = sum(r["closing_balance"] for r in tally_rows)
        # Authoritative when available (owner decision, see
        # _tally_group_outstanding_total()'s own docstring); ledger-level
        # sum is only ever a fallback when Tally's own Balance Sheet
        # report itself is unreachable, and is labeled as such below.
        total_out = group_total if group_total is not None else ledger_level_sum
        od_pct = min(total_out / od_limit * 100, 100) if od_limit else 0
        top_out = sorted(tally_rows, key=lambda r: -r["closing_balance"])[:10]

        # MASTER TASK v3 — multi-company fix. Additive, never required to
        # reconcile with total_outstanding above (see _tally_bill_wise_
        # outstanding()'s own comment) — a real but PARTIAL bill-wise
        # view, present only for companies whose Bills Receivable report
        # actually returns data (company 2; company 1's returns empty).
        bill_wise_rows = _tally_bill_wise_outstanding()
        bill_wise_buckets = {name: 0.0 for name in ("days_0_30", "days_30_60", "days_60_90", "days_90_180", "days_180_360", "days_360_plus")}
        for row in bill_wise_rows:
            for name in bill_wise_buckets:
                bill_wise_buckets[name] += row.get(name, 0.0)
        bill_wise_top = sorted(bill_wise_rows, key=lambda r: -r["total_outstanding"])[:10]

        return {
            "total_outstanding": total_out,
            "od_limit": od_limit,
            "od_pct": od_pct,
            "od_free": max(od_limit - total_out, 0),
            "critical_amount": 0,
            "critical_count": 0,
            "overdue_count": len(tally_rows),
            "top_outstanding": [{"client": r["ledger_name"], "amount": r["closing_balance"]} for r in top_out],
            "aging": {},
            "source": "tally_balance_sheet_group" if group_total is not None else "tally_ledger_level_fallback",
            "ageing_available": False,
            # Reconciliation (owner decision, 2026-11-05) — the ledger-level
            # list is party-wise detail only; this makes the gap against
            # the authoritative Tally group total explicit rather than
            # letting the two numbers silently disagree.
            "ledger_level_sum": ledger_level_sum,
            "reconciliation_diff": (total_out - ledger_level_sum) if group_total is not None else None,
            "bill_wise_available": bool(bill_wise_rows),
            "bill_wise_total": sum(r["total_outstanding"] for r in bill_wise_rows),
            "bill_wise_bill_count": sum(r["bill_count"] for r in bill_wise_rows),
            "bill_wise_aging": bill_wise_buckets,
            "bill_wise_top_customers": [
                {"client": r["client_name"], "amount": r["total_outstanding"], "aging_category": r["aging_category"]}
                for r in bill_wise_top
            ],
        }

    # Owner decision (2026-11-05) — Tally-only mode. Tally having no
    # ledger_outstanding data at all is reported honestly as
    # NOT_AVAILABLE — never a silent read of the now-archived Excel
    # outstanding register. DATA_SOURCE=excel (explicit opt-in only)
    # still runs the original Excel fallback below for a future
    # owner-directed rollback.
    from utils.data_source_mode import is_tally_only

    if is_tally_only():
        return {
            "total_outstanding": None, "od_limit": od_limit, "od_pct": None,
            "od_free": None, "critical_amount": None, "critical_count": None,
            "overdue_count": None, "top_outstanding": [], "aging": {},
            "source": "tally_ledger_level", "ageing_available": False,
            "status": "DATA_NOT_AVAILABLE",
            "reason": "Tally has no ledger_outstanding data (never synced for the open company).",
        }

    # Real bug fix 2026-11-10: this branch is only reached when the owner
    # has explicitly opted into DATA_SOURCE=excel AND Tally's own ledger/
    # group totals are unavailable — its whole point is "use Excel," so
    # it must call the explicit Excel-only loader, not the now-Tally-
    # bill-wise-first load_outstanding() (which would otherwise return
    # real Tally bill-wise data here even in an explicit Excel fallback,
    # defeating the DATA_SOURCE=excel opt-in).
    df = _load_outstanding_from_excel()

    if df.empty:
        bill_df = load_all_billing()
        if not bill_df.empty and "outstanding_amount" in bill_df.columns:
            total_out = bill_df["outstanding_amount"].sum()
            pending   = bill_df[bill_df["payment_status"] == "pending"]
            return {
                "total_outstanding": total_out,
                "od_limit":    od_limit,
                "od_pct":      min(total_out / od_limit * 100, 100) if od_limit else 0,
                "od_free":     max(od_limit - total_out, 0),
                "critical_count":  0,
                "overdue_count":   len(pending),
                "top_outstanding": [],
                "aging":           {},
                "source": "excel_billing",
                "ageing_available": False,
            }
        return {"total_outstanding":0,"od_limit":od_limit,"od_pct":0,
                "od_free":od_limit,"critical_count":0,"overdue_count":0,
                "top_outstanding":[],"aging":{},
                "source": "none", "ageing_available": False}

    total_out = df["pending_amount"].sum() if "pending_amount" in df.columns else 0
    od_pct    = min(total_out / od_limit * 100, 100) if od_limit else 0

    aging = {}
    for col, label in [("days_0_30","0-30"),("days_30_60","30-60"),
                        ("days_60_90","60-90"),("days_90_180","90-180"),
                        ("days_180_360","180-360"),("days_360_plus","360+")]:
        if col in df.columns:
            aging[label] = pd.to_numeric(df[col], errors="coerce").fillna(0).sum()

    top_out = []
    if "client_name" in df.columns and "pending_amount" in df.columns:
        df_clean = _dedup(df)
        top = df_clean.groupby("client_name")["pending_amount"].sum().nlargest(10)
        top_out = [{"client": k, "amount": v} for k, v in top.items()]

    return {
        "total_outstanding": total_out,
        "od_limit":          od_limit,
        "od_pct":            od_pct,
        "od_free":           max(od_limit - total_out, 0),
        "critical_amount":   aging.get("360+", 0),
        "critical_count":    int((df["days_360_plus"] > 0).sum()) if "days_360_plus" in df.columns else 0,
        "overdue_count":     len(df),
        "top_outstanding":   top_out,
        "aging":             aging,
        "source": "excel_outstanding",
        "ageing_available": True,
    }


def get_complete_dashboard() -> dict:
    pl  = calculate_pl()
    wc  = calculate_working_capital()
    gst = calculate_gst_analysis()
    sal = calculate_salary_analysis()
    out = calculate_outstanding_analysis()
    od  = _get_od_settings()

    # Owner decision (2026-11-05) — pl/out fields can now be real None
    # (Tally genuinely has no data for a factor) instead of always a
    # number — never compared with `<`/`>` directly, which would raise
    # TypeError; a None factor is simply skipped rather than guessed.
    score = 100
    if pl.get("np_margin") is not None:
        if pl["np_margin"] < 10:      score -= 20
        if pl["np_margin"] < 5:       score -= 10
    if out.get("od_pct") is not None:
        if out["od_pct"] > 80:        score -= 20
        if out["od_pct"] > 60:        score -= 10
    if pl.get("collection_pct") is not None and pl["collection_pct"] < 70:
        score -= 15
    if (out.get("critical_amount") or 0) > 500000: score -= 10

    if score >= 80:   health = "Excellent 🟢"
    elif score >= 60: health = "Good 🟡"
    elif score >= 40: health = "Fair 🟠"
    else:             health = "Poor 🔴"

    return {
        "pl":          pl,
        "wc":          wc,
        "gst":         gst,
        "salary":      sal,
        "outstanding": out,
        "od_settings": od,
        "health_score":  score,
        "health_status": health,
        "generated_at":  datetime.now().strftime("%d-%b-%Y %H:%M"),
    }


# Phase 82 — ask_ca_agent() (the "CA AGENT" section) was removed here.
# Its one unique capability (P&L/GST/Salary/Working-Capital/OD Q&A) was
# migrated to the main /api/ai/chat path in Phase 79
# (fastapi_service/routers/ai_chat.py::_tool_get_financial_summary,
# registered as the get_financial_summary tool), and its last real
# callers (Next.js's /ca-chat, retired Phase 81; the legacy Streamlit app
# login_dashboard.py and the old Vite/React web/ app, retired this phase)
# are all gone. get_complete_dashboard() and every calculate_* function
# below are untouched — they remain the live source for the /pl, /gst,
# /salary, /working-capital, /outstanding, /cashflow REST endpoints and
# for get_financial_summary alike.


if __name__ == "__main__":
    print("=" * 60)
    print("PERMAWELD FINANCE REPORT")
    print("=" * 60)
    dash = get_complete_dashboard()
    pl   = dash["pl"]
    out  = dash["outstanding"]
    print(f"\nHealth: {dash['health_score']}/100 — {dash['health_status']}")
    print(f"Revenue:    Rs {pl['total_revenue']:>15,.0f}")
    print(f"Net Profit: Rs {pl['net_profit']:>15,.0f} ({pl['np_margin']:.1f}%)")
    print(f"Outstanding:Rs {out['total_outstanding']:>15,.0f}")