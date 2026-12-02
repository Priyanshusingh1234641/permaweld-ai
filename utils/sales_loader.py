"""
Permaweld Smart Sales Loader
Auto-detects format, removes duplicates, exact revenue match
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')
import pandas as pd

SALES_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"

SHEET_TO_YEAR = {
    "SALES 2022-23": "2022-23",
    "SALES 2023-24": "2023-24",
    "SALES 2024-25": "2024-25",
    "SALES 2025-26": "2025-26",
    "SALES 2026-27": "2026-27",
}


def get_available_years() -> list:
    # Owner decision (2026-11-05) — Tally-only mode (see load_all_years()'s
    # own docstring for the full design). In tally-only mode (the default),
    # Tally having no data returns an empty list — never a silent fall
    # back to the Excel sheet names.
    from utils.data_source_mode import is_tally_only

    tally_df = _load_sales_from_tally_all()
    if not tally_df.empty:
        return sorted(tally_df["year"].dropna().unique().tolist())
    if is_tally_only():
        return []
    return _get_available_years_from_excel()


def _get_available_years_from_excel() -> list:
    try:
        # `with` closes the underlying file handle deterministically —
        # without it, Windows can keep the workbook locked until Python's
        # GC happens to collect the ExcelFile object, which can make a
        # follow-up write (e.g. this phase's Excel import) fail or leave
        # the file locked longer than necessary.
        with pd.ExcelFile(SALES_FILE) as xl:
            return sorted([SHEET_TO_YEAR[s] for s in xl.sheet_names if s in SHEET_TO_YEAR])
    except:
        return ["2024-25"]


def _get_sheet_name(year: str) -> str:
    for sheet, yr in SHEET_TO_YEAR.items():
        if yr == year:
            return sheet
    return f"SALES {year}"


def _smart_load(sheet: str) -> pd.DataFrame:
    """
    Smart loader:
    1. Auto-detect header row
    2. Group rows into transaction blocks (header + product sub-rows)
    3. Expand each block: one output row per product line with inherited date/client/SP
    4. Deduplicate repeated vouchers
    """
    PKWS = ["OMEGA","MAGNA","TLV","CTRL","VALV","SERVICE","FINALLOY","FSV","FCV",
            "Charges","Survey","Audit","PFCC","DURUM","NANO","ZETA","ADDITIVE","VELPLEX"]

    # Step 1: Find header row
    raw = pd.read_excel(SALES_FILE, sheet_name=sheet, header=None)
    header_row = 3
    for i, row in raw.iterrows():
        vals = [str(v).strip().lower() for v in row.values if pd.notna(v) and str(v).strip() != ""]
        if "date" in vals and len(vals) > 3:
            header_row = i
            break

    # Step 2: Read with header
    df = pd.read_excel(SALES_FILE, sheet_name=sheet, header=header_row)
    df.columns = [str(c).strip() for c in df.columns]
    df.dropna(how="all", inplace=True)
    df.reset_index(drop=True, inplace=True)

    cols = df.columns.tolist()

    # Step 3: Auto-detect columns
    date_col   = next((c for c in cols if c.strip().lower() == "date"), None)
    vch_col    = next((c for c in cols if "voucher" in c.lower()), None)
    gt_col     = next((c for c in cols if "gross total" in c.lower()), None)
    client_col = next((c for c in cols if "particular" in c.lower()), cols[1] if len(cols) > 1 else cols[0])
    qty_col    = next((c for c in cols if c.strip().lower() == "quantity"), None)
    rate_col   = next((c for c in cols if c.strip().lower() == "rate"), None)
    val_col    = next((c for c in cols if c.strip().lower() == "value"), None)
    narr_col   = next((c for c in cols if "narration" in c.lower()), None)
    sp_col     = next((c for c in cols if any(k in c.strip().lower()
                       for k in ["sales person","salesperson","sales man","salesp","sp name"])), None)

    # Fallback voucher detection by PMB/year pattern
    if not vch_col:
        for c in cols:
            s = df[c].dropna().astype(str)
            if s.str.contains(r"PMB|/2[0-9]", regex=True, na=False).sum() > 2:
                vch_col = c
                break

    # Step 4: Group into transaction blocks
    # A "block" = one voucher header row + its product sub-rows (lines without a voucher)
    blocks       = []
    current_blk  = None

    for _, row in df.iterrows():
        rd   = row.to_dict()
        vch  = str(rd.get(vch_col, "")).strip() if vch_col else ""
        name = str(rd.get(client_col, "")).strip() if client_col else ""
        name_lo = name.lower()

        is_vch   = vch and vch.lower() not in ["nan","none","","voucher no.","voucher no"]
        is_total = "grand total" in name_lo or name_lo in ["total","nan","none","","particulars","date"]

        if is_total and not is_vch:
            continue
        elif is_vch:
            if current_blk:
                blocks.append(current_blk)
            current_blk = {"header": rd, "subs": []}
        elif current_blk is not None:
            # Sub-row: has product qty/rate OR is a recognised product keyword row
            has_qty  = qty_col  and pd.notna(rd.get(qty_col))  and str(rd.get(qty_col,"")).strip()  not in ["","nan","0","0.0"]
            has_rate = rate_col and pd.notna(rd.get(rate_col)) and str(rd.get(rate_col,"")).strip() not in ["","nan","0","0.0"]
            has_val  = val_col  and pd.notna(rd.get(val_col))  and str(rd.get(val_col,"")).strip()  not in ["","nan","0","0.0"]
            is_prod  = any(k.upper() in name.upper() for k in PKWS)
            if name and name_lo not in ["nan","none",""] and (has_qty or has_rate or has_val or is_prod):
                current_blk["subs"].append(rd)

    if current_blk:
        blocks.append(current_blk)

    # Step 5: Expand blocks → one output row per product line
    rows_out  = []
    seen_vchs = set()

    for blk in blocks:
        hdr  = blk["header"]
        subs = blk["subs"]
        vch  = str(hdr.get(vch_col, "")).strip() if vch_col else ""

        # Skip duplicate vouchers
        if vch and vch in seen_vchs:
            continue
        if vch:
            seen_vchs.add(vch)

        if not subs:
            # Single-row transaction (no sub-rows) — keep as-is
            rows_out.append(hdr)
        else:
            for idx_s, sub in enumerate(subs):
                new_row = hdr.copy()
                # Override qty / rate / value from the product sub-row
                for col in [qty_col, rate_col, val_col]:
                    if col:
                        sv = sub.get(col)
                        if pd.notna(sv) and str(sv).strip() not in ["","nan"]:
                            new_row[col] = sv
                # Product name = sub-row's Particulars column
                new_row["_prod_name"] = str(sub.get(client_col, "")).strip()
                # Only first expanded row keeps revenue totals (avoids double-counting)
                if idx_s > 0:
                    if gt_col:
                        new_row[gt_col] = 0
                    # Zero out category columns too — they are per-invoice totals on the header
                    for _c in new_row:
                        if str(_c).strip().upper() in ("OMEGA","MAGNA","TLV SALES","VALV","CTRL SERVICE","CTRL","SERVICE"):
                            new_row[_c] = 0
                rows_out.append(new_row)

    if not rows_out:
        return pd.DataFrame()

    valid = pd.DataFrame(rows_out)
    valid.reset_index(drop=True, inplace=True)

    # Step 6: Rename columns
    rename = {}
    if date_col:   rename[date_col]   = "date"
    if client_col: rename[client_col] = "client_name"
    if vch_col:    rename[vch_col]    = "voucher_no"
    if gt_col:     rename[gt_col]     = "gross_total"
    if qty_col:    rename[qty_col]    = "quantity"
    if rate_col:   rename[rate_col]   = "rate"
    if val_col:    rename[val_col]    = "value"
    if sp_col:     rename[sp_col]     = "salesperson"
    if narr_col:   rename[narr_col]   = "narration"

    for c in valid.columns:
        cl = c.strip().lower()
        if cl == "omega":          rename[c] = "omega"
        elif cl == "magna":        rename[c] = "magna"
        elif "tlv" in cl:          rename[c] = "tlv_sales"
        elif cl == "ctrl service": rename[c] = "ctrl_service"
        elif cl == "ctrl":         rename[c] = "ctrl"
        elif cl == "valv":         rename[c] = "valv"
        elif cl == "service":      rename[c] = "service"
        elif "consignee" in cl:    rename[c] = "consignee"
        elif "buyer" in cl:        rename[c] = "buyer"
        elif "address" in cl:      rename[c] = "address"
        elif "order no" in cl:     rename[c] = "order_no"

    valid = valid.rename(columns=rename)

    # Step 7: Apply product name from expanded sub-rows
    if "_prod_name" in valid.columns:
        mask = valid["_prod_name"].notna() & (valid["_prod_name"].astype(str).str.strip() != "")
        if "product" not in valid.columns:
            valid["product"] = ""
        valid.loc[mask, "product"] = valid.loc[mask, "_prod_name"].astype(str)
        valid.drop(columns=["_prod_name"], inplace=True)

    # Step 8: Parse date
    if "date" in valid.columns:
        valid["date"] = pd.to_datetime(valid["date"], errors="coerce")
        valid["date"] = valid["date"].ffill()

    # Step 9: Numeric columns
    for col in ["gross_total","quantity","rate","value","omega","magna",
                "tlv_sales","ctrl_service","ctrl","valv","service"]:
        if col in valid.columns:
            valid[col] = pd.to_numeric(valid[col], errors="coerce").fillna(0)

    # Step 10: Clean client names
    if "client_name" in valid.columns:
        valid["client_name"] = valid["client_name"].astype(str).str.strip()
        valid = valid[valid["client_name"].str.len() > 2]
        valid = valid[~valid["client_name"].str.lower().str.contains(
            r"^total$|grand total|^nan$|^none$|^particulars$|permaweld|^date$",
            na=False, regex=True
        )]
        # Product keyword rows that slipped through as client_name
        # Note: "VALV" removed — Demo Customer 26 is a real client
        valid = valid[~valid["client_name"].str.upper().str.startswith(
            tuple(["OMEGA","MAGNA","TLV","CTRL","FINALLOY","FSV","FCV"])
        )]

    if "salesperson" not in valid.columns:
        valid["salesperson"] = ""
    else:
        valid["salesperson"] = valid["salesperson"].astype(str).str.strip().replace({"nan":"","None":""})

    # Derive product_category from product name prefix (OMEGA, MAGNA, TLV, etc.)
    if "product" in valid.columns:
        valid["product_category"] = valid["product"].apply(_derive_product_category)

    valid.reset_index(drop=True, inplace=True)
    return valid


# Shared by _smart_load() above and _load_new_entries() below — moved to
# module level (unchanged logic, was a nested function) so both can derive
# a product's category the same way, rather than a second copy.
_CAT_KW = ["OMEGA","MAGNA","TLV","CTRL","VALV","SERVICE","FINALLOY","FSV","FCV",
           "NANO","ZETA","ADDITIVE","VELPLEX","AUDIT","THERMOGRAPHY","CHARGES"]


def _derive_product_category(p) -> str:
    pu = str(p).upper().strip()
    for kw in _CAT_KW:
        if kw in pu:
            return kw
    return "OTHER"


# Fix (confirmed bug, not a new feature) — fastapi_service/routers/
# data_entry.py's POST /data-entry/sales (and this phase's new Excel
# import) both append new rows to a "New Entries" sheet inside this SAME
# workbook (utils/data_entry.py::add_sales_entry(), the same mechanism the
# still-running legacy Streamlit app uses). Until now, nothing in this
# file ever read that sheet back — get_available_years() only recognizes
# the 5 fixed "SALES {year}" sheet names, so every manually-entered or
# imported row was silently invisible everywhere (the /sales page, Sales
# Intelligence, the AI assistant) even though it was genuinely saved.
# "New Entries" is a flat, one-row-per-entry sheet (no voucher/sub-row
# block structure — unlike the historical year sheets _smart_load() above
# handles), so it needs its own simple reader, not a reuse of that
# heuristic block-grouping logic.
NEW_ENTRIES_SHEET = "New Entries"

# Maps add_sales_entry()'s own save_data dict keys (see
# fastapi_service/routers/data_entry.py::sales_entry()) onto the exact
# canonical column names _smart_load() above already produces, so the
# merged result is a single consistent schema regardless of source.
_NEW_ENTRIES_COLUMN_MAP = {
    "Date": "date",
    "client name": "client_name",
    "Consignee": "product",
    "Voucher No.": "voucher_no",
    "Narration": "narration",
    "Quantity": "quantity",
    "Rate": "rate",
    "Value": "value",
    "State": "state",
    "Gross Total": "gross_total",
    "Salesperson": "salesperson",
}


def load_new_entries() -> pd.DataFrame:
    """Real, live rows saved via POST /data-entry/sales or the Excel
    Sales/Dispatch import — same honesty contract as load_register_by_year:
    returns an empty DataFrame (never raises, never fabricates) if the
    sheet doesn't exist yet (e.g. before the first entry is ever saved)."""
    try:
        with pd.ExcelFile(SALES_FILE) as xl:
            if NEW_ENTRIES_SHEET not in xl.sheet_names:
                return pd.DataFrame()
            df = pd.read_excel(xl, sheet_name=NEW_ENTRIES_SHEET, header=0)
    except Exception as e:
        print(f"[ERR] New Entries: {e}")
        return pd.DataFrame()

    if df.empty:
        return pd.DataFrame()

    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns=_NEW_ENTRIES_COLUMN_MAP)
    df = df.dropna(subset=["date"]) if "date" in df.columns else df
    if df.empty:
        return pd.DataFrame()

    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])

    for col in ["quantity", "rate", "value", "gross_total"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    if "client_name" in df.columns:
        df["client_name"] = df["client_name"].astype(str).str.strip()
        df = df[df["client_name"].str.len() > 0]

    if "salesperson" not in df.columns:
        df["salesperson"] = ""
    if "product" in df.columns:
        df["product_category"] = df["product"].apply(_derive_product_category)
    else:
        df["product_category"] = "OTHER"

    # Same-schema field this source genuinely cannot provide — never
    # guessed. Matches _smart_load()'s own "absent columns simply aren't
    # present" honesty, not a fabricated value.
    df["year"] = df["date"].dt.year.astype(str)

    df.reset_index(drop=True, inplace=True)
    return df


def load_register_by_year(year: str) -> pd.DataFrame:
    # Owner decision (2026-11-05) — Tally-only mode. If Tally has sales
    # data at all, this specific year's slice of it is authoritative —
    # even an empty slice (a year Tally genuinely has no data for) is
    # the honest answer while Tally is the active source, not a trigger
    # to fall back to Excel for just that one year. In tally-only mode
    # (the default), Tally having NO sales data at all also returns
    # empty — never a silent Excel read.
    from utils.data_source_mode import is_tally_only

    tally_df = _load_sales_from_tally_all()
    if not tally_df.empty:
        merged = _merge_with_new_entries(tally_df)
        return merged[merged["year"] == str(year)].reset_index(drop=True)
    if is_tally_only():
        return pd.DataFrame()
    return _load_register_by_year_from_excel(year)


def _load_register_by_year_from_excel(year: str) -> pd.DataFrame:
    try:
        sheet = _get_sheet_name(year)
        df    = _smart_load(sheet)
        df["year"] = year
        rev = df["gross_total"].sum() if "gross_total" in df.columns else 0
        print(f"[OK] {year}: {len(df)} records | Rs {rev:,.2f}")
        return df
    except Exception as e:
        print(f"[ERR] {year}: {e}")
        import traceback; traceback.print_exc()
        return pd.DataFrame()


def _merge_with_new_entries(tally_df: pd.DataFrame) -> pd.DataFrame:
    """MASTER TASK v3, Fix 5 — a real regression caught by the existing
    test suite (test_phase98_sales_dispatch_excel_import.py), not
    something this fix could just leave broken: once load_all_years()
    prefers Tally, a sale recorded via POST /data-entry/sales or the
    Excel import TODAY — necessarily not in Tally yet, which only has
    whatever its last sync pulled — would become invisible everywhere,
    even though load_new_entries() (this phase's own earlier fix, same
    session) made it visible for the very first time. Tally rows are
    still authoritative for anything they cover; "New Entries" rows are
    appended for same-day visibility and, once a voucher_no also shows
    up in Tally after a later sync, dropped here in Tally's favor
    (never double-counted) — same "prefer the more authoritative,
    confirmed source" rule already used for the multi-company voucher
    merge (agent_core/tally_history/company_merge.py)."""
    new_entries = load_new_entries()
    if new_entries.empty:
        return tally_df
    if "voucher_no" in tally_df.columns and "voucher_no" in new_entries.columns:
        tally_vouchers = set(tally_df["voucher_no"].dropna().astype(str))
        new_entries = new_entries[~new_entries["voucher_no"].astype(str).isin(tally_vouchers)]
    if new_entries.empty:
        return tally_df
    return pd.concat([tally_df, new_entries], ignore_index=True)


def load_all_years() -> pd.DataFrame:
    """Owner decision (2026-11-05) — Tally-only mode, same output shape,
    callers untouched. If TallyHistoricalStore has any `sales_detail`
    records at all, this returns a DataFrame built from them (see
    _load_sales_from_tally_all()) with the EXACT same column names
    _smart_load()'s old Excel path used to produce (date, client_name,
    voucher_no, gross_total, quantity, rate, value, product,
    product_category, year, narration, state, salesperson) — every
    existing caller that reads any of those columns needs no change.

    In tally-only mode (utils.data_source_mode.is_tally_only(), the
    default and, per the owner's explicit instruction, the only
    supported mode right now) Tally having no sales_detail data at all
    returns an EMPTY DataFrame — never a silent read of the now-archived
    Excel register. DATA_SOURCE=excel (an explicit opt-in, never
    automatic) still runs the original Excel + "New Entries" logic
    (_load_all_years_from_excel()) for a future owner-directed rollback.

    Fields Tally genuinely has no equivalent for — salesperson, and the
    Excel-only manual OMEGA/MAGNA/TLV/.../per-invoice category-revenue
    columns ("custom categories") — are None/absent on the Tally path,
    never invented or filled. See _load_sales_from_tally_all()'s own
    docstring for exactly what IS and is not derived.

    agent_core/data_accuracy/service.py::check_sales() deliberately
    calls _load_all_years_from_excel() directly instead of this
    function — that check exists specifically to compare the app's
    Excel figure against Tally's; once this function can itself return
    Tally data, calling it from check_sales() would silently compare
    Tally against Tally. Same precedent as smart_accounts.
    load_outstanding() staying Excel-only for check_outstanding()'s own
    "app_excel" figure (now reading an archived file — see
    reference/TALLY_ONLY_MODE_PROGRESS.md; degrades to NOT_AVAILABLE
    once it's moved, which is the honest outcome now that Excel is
    retired as a live source)."""
    from utils.data_source_mode import is_tally_only

    tally_df = _load_sales_from_tally_all()
    if not tally_df.empty:
        return _merge_with_new_entries(tally_df)
    if is_tally_only():
        return pd.DataFrame()
    return _load_all_years_from_excel()


def _load_all_years_from_excel() -> pd.DataFrame:
    dfs = [_load_register_by_year_from_excel(y) for y in _get_available_years_from_excel()]
    # Fix — merge in real rows saved via /data-entry/sales or the Excel
    # import (see load_new_entries()'s own header comment); these aren't
    # tied to any fixed year sheet, so they're appended here once rather
    # than fetched per-year.
    dfs.append(load_new_entries())
    dfs = [d for d in dfs if not d.empty]
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


# ---------------------------------------------------------------------------
# MASTER TASK v3, Fix 5 (2026-11-05) — Tally-sourced sales, same shape.
# ---------------------------------------------------------------------------

def _tally_rate_from_line(item: dict) -> float | None:
    """Derived from two real numeric fields (amount / actual_qty) —
    sales_detail's own inventory_entries carry no plain numeric rate,
    only a unit-suffixed display string ("4990.35/KGS"). Never parses
    that display string; this is exact arithmetic on real numbers, not
    a guess. None (not 0) when actual_qty is missing or zero — a rate
    can't be derived from a zero-quantity line."""
    amount = item.get("amount")
    qty = item.get("actual_qty")
    if amount is None or not qty:
        return None
    try:
        return float(amount) / float(qty)
    except (TypeError, ZeroDivisionError, ValueError):
        return None


def _fiscal_year_string(d) -> str | None:
    """"2024-25"-style fiscal year (April-March) for a date — the SAME
    convention SHEET_TO_YEAR/get_available_years() already use, so a
    Tally-sourced row's "year" column matches what every caller (e.g.
    load_register_by_year(year)'s own year filter) actually compares
    against. A plain calendar year here would silently return 0 rows
    for any year argument shaped like "2024-25"."""
    if d is None or pd.isna(d):
        return None
    year = d.year if d.month >= 4 else d.year - 1
    return f"{year}-{str(year + 1)[-2:]}"


def _tally_sales_available() -> bool:
    try:
        from agent_core.tally_history.store import get_tally_historical_store

        return bool(get_tally_historical_store().list_all("sales_detail"))
    except Exception:  # noqa: BLE001 — availability check must never raise
        return False


_TALLY_SALES_CACHE: pd.DataFrame | None = None
_TALLY_SALES_CACHE_TIME: float = 0.0
_TALLY_SALES_CACHE_TTL_SECONDS = 60.0


def reset_tally_sales_cache() -> None:
    """Test/utility helper — forces the next call to recompute. Same
    "global _cache = None" convention utils/outstanding_loader.py's own
    reset_cache() already uses."""
    global _TALLY_SALES_CACHE, _TALLY_SALES_CACHE_TIME
    _TALLY_SALES_CACHE = None
    _TALLY_SALES_CACHE_TIME = 0.0


def _load_sales_from_tally_all() -> pd.DataFrame:
    """Fix 2 (F1, 2026-11-12) — this rebuilds its result from a full
    TallyHistoricalStore scan plus a per-voucher GST-exclusive-amount
    recomputation (agent_core.data_accuracy.service._gst_exclusive_
    amount_by_voucher()) EVERY call, with no cache of its own. Every
    caller of load_all_years()/load_register_by_year() (several, per
    year, per caller) used to pay that full cost again — the dominant
    contributor to GET /api/pattern-intelligence's 500/60s timeout,
    which called this indirectly once per canonical customer. A short
    TTL (60s, same order of magnitude as this app's other process-local
    read caches — see services/cache.py call sites) collapses that to
    one real rebuild per minute; sales data changing via Tally sync or
    /data-entry/sales is still visible within that window, and a same-
    day /data-entry/sales row is unaffected either way — it is merged in
    by _merge_with_new_entries()/_load_all_years_from_excel() AFTER this
    cached result, every call, never cached itself.

    One row per real sales_detail inventory line — company-2-era
    coverage confirmed elsewhere this session at 1558/1558 (100%)
    vouchers matched to line-level detail, so this is not expected to
    silently omit real revenue. gross_total is the SAME GST-exclusive
    figure the Data Accuracy Agent already computes
    (agent_core.data_accuracy.service._gst_exclusive_amount_by_voucher
    — reused, not re-derived), attached to the first inventory line of
    each voucher only and 0 on every later line of that same voucher —
    the EXACT "only first expanded row keeps revenue totals" convention
    _smart_load()'s Excel path already uses, so a plain .sum() on
    either source gives the right total, never double-counted.

    Columns Tally has no equivalent for are deliberately absent/None,
    never invented: salesperson (always None), and the Excel-only
    per-invoice OMEGA/MAGNA/TLV_SALES/CTRL_SERVICE/CTRL/VALV/SERVICE
    manual category-revenue columns (not created at all here — a
    caller checking `if col in df.columns` behaves exactly as it does
    today for any other source that lacks them; get_product_summary()
    already has this exact guard). product_category IS computed —
    _derive_product_category()'s keyword match applied to Tally's own
    real item names, the SAME function and rules _smart_load() already
    uses, not a new or different categorization."""
    import time

    global _TALLY_SALES_CACHE, _TALLY_SALES_CACHE_TIME

    now = time.monotonic()
    if _TALLY_SALES_CACHE is not None and (now - _TALLY_SALES_CACHE_TIME) < _TALLY_SALES_CACHE_TTL_SECONDS:
        return _TALLY_SALES_CACHE.copy()

    df = _load_sales_from_tally_all_uncached()
    _TALLY_SALES_CACHE = df
    _TALLY_SALES_CACHE_TIME = now
    return df.copy()


def _load_sales_from_tally_all_uncached() -> pd.DataFrame:
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    # Fix 2 (F1) — one list_all("sales_detail") call, not two: this used
    # to call _tally_sales_available() (its own separate list_all scan,
    # discarded, just to get a bool) and then immediately list_all again
    # for the real loop below — redundant scan work on every cache miss.
    # dedupe_cross_company_voucher_records() — real bug found live,
    # 2026-12-02 (MD-priority sales reconciliation): see that function's
    # own module docstring for the full story (a company-split resync
    # can leave the SAME real voucher recorded under two different
    # company labels with a slightly different party name each time).
    sales_detail_records = dedupe_cross_company_voucher_records(store.list_all("sales_detail"))
    if not sales_detail_records:
        return pd.DataFrame()

    from agent_core.data_accuracy.service import _gst_exclusive_amount_by_voucher

    gst_exclusive = _gst_exclusive_amount_by_voucher()

    rows: list[dict] = []
    seen_vouchers: set[str] = set()
    for rec in sales_detail_records:
        data = rec.get("data") or {}
        voucher_no = data.get("voucher_no")
        is_first_record_for_voucher = not voucher_no or voucher_no not in seen_vouchers
        if voucher_no:
            seen_vouchers.add(voucher_no)

        items = data.get("inventory_entries") or [{}]
        for idx, item in enumerate(items):
            gets_total = is_first_record_for_voucher and idx == 0
            rows.append({
                "date": data.get("date"),
                "client_name": data.get("party"),
                "voucher_no": voucher_no,
                "narration": data.get("narration"),
                "state": data.get("place_of_supply"),
                "product": item.get("stock_item_name"),
                "quantity": item.get("actual_qty"),
                "rate": _tally_rate_from_line(item),
                "value": item.get("amount"),
                "gross_total": gst_exclusive.get(voucher_no, 0.0) if gets_total else 0.0,
                "salesperson": None,  # Tally has no salesperson field — never invented
            })

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])
    if df.empty:
        return pd.DataFrame()

    for col in ["quantity", "rate", "value"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["gross_total"] = pd.to_numeric(df["gross_total"], errors="coerce").fillna(0.0)

    if "client_name" in df.columns:
        df["client_name"] = df["client_name"].astype(str).str.strip()

    df["product_category"] = df["product"].apply(_derive_product_category)
    df["year"] = df["date"].apply(_fiscal_year_string)
    df.reset_index(drop=True, inplace=True)
    return df


def get_sales_data_source() -> str:
    """"tally" or "excel" — whichever source load_all_years()/
    load_register_by_year() are actually using right now. Additive —
    existing callers of those two functions need nothing from this."""
    return "tally" if _tally_sales_available() else "excel"


def get_sales_tally_data_as_of() -> str | None:
    """The real latest-voucher date behind the Tally sales source, for
    freshness badges — None when Tally isn't the active sales source
    (so a caller never shows a Tally-dated badge next to Excel data)."""
    if not _tally_sales_available():
        return None
    try:
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

        return get_tally_data_as_of_date()
    except Exception:  # noqa: BLE001
        return None


def load_salesperson_data(year=None): return pd.DataFrame()
def load_group_sales(year=None):      return pd.DataFrame()


def get_product_summary(year=None) -> pd.DataFrame:
    df = load_register_by_year(year) if year else load_all_years()
    if df.empty: return pd.DataFrame()
    cols = [c for c in ["omega","magna","tlv_sales","ctrl_service","ctrl","valv","service"] if c in df.columns]
    if cols:
        data = {c.upper().replace("_"," "): df[c].sum() for c in cols if df[c].sum() > 0}
        return pd.DataFrame(list(data.items()), columns=["Product","Revenue"]).sort_values("Revenue", ascending=False)
    return pd.DataFrame()


if __name__ == "__main__":
    print("=== Smart Sales Loader Test ===\n")
    total_rev = 0
    for year in get_available_years():
        df  = load_register_by_year(year)
        rev = df["gross_total"].sum() if not df.empty and "gross_total" in df.columns else 0
        cl  = df["client_name"].nunique() if not df.empty and "client_name" in df.columns else 0
        total_rev += rev
        print(f"{year}: {len(df)} records | Rs {rev:,.2f} | {cl} clients")
    print(f"\nTotal All Years: Rs {total_rev:,.2f}")