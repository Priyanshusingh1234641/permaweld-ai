"""
Permaweld Smart Stock Loader — Complete Rewrite
Excel layout: 3 sections side-by-side
  Cols A-F  (0-5):   OMEGA  — Product | Pack | Grade | Qty | Dispatch | Bal.Qty
  Cols G-L  (6-11):  CTRL   — Product | Pack | Grade | Qty | Dispatch | Bal.Qty
  Cols M-Q  (12-16): TLV    — Product | Size | Qty   | Dispatch | Bal.Qty

Sub-categories:
  OMEGA: GREASE & OIL, ADDITIVE, ZETA LUBE
  CTRL:  CTRL KIT, NANO PAINT, MAGNA, TLV REPAIR KIT
  TLV:   STEAM TRAP, VELPLEX (→ own category)
"""
import pandas as pd
import os, json, glob
from datetime import datetime

STOCK_DIR    = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock"
DISPATCH_LOG = r"C:\Users\rajpu\Desktop\permaweld_ai\data\dispatch_log.json"
_cache       = {}

# Sub-category header markers (normalised upper)
_OMEGA_SUBCATS = {"GREASE & OIL", "ADDITIVE", "ZETA LUBE"}
_CTRL_SUBCATS  = {"NANO PAINT", "MAGNA", "TLV - REPAIR KIT", "TLV-REPAIR KIT",
                  "TLV REPAIR KIT", "CTRL STD  KIT", "CTRL SAFE KIT",
                  "CTRL STD KIT", "CTRL SAFE KIT"}
_TLV_SUBCATS   = {"VELPLEX"}
_ALL_TOP       = {"OMEGA", "CTRL", "TLV", "MAGNA", "VELPLEX",
                  "ADDITIVE", "ZETA LUBE", "STOCK LIST", "PRODUCT", "PACK", "GRADE"}


def _get_files():
    files = []
    for p in ["stock_data*.xlsx", "Stock*.xlsx", "inventory*.xlsx"]:
        files += glob.glob(os.path.join(STOCK_DIR, p))
    return sorted(list(set(files)))


def _clean_val(v):
    s = str(v).strip()
    return "" if s.lower() in ("nan", "none", "", "nat") else s


def _to_float(v):
    try:
        return float(str(v).replace(",", "").strip())
    except:
        return 0.0


def _omega_name(raw_product, sub_cat):
    """Generate meaningful OMEGA product display name."""
    p = _clean_val(raw_product)
    if not p:
        return ""
    pu = p.upper()
    # Already has OMEGA prefix
    if pu.startswith("OMEGA"):
        return p
    # Pure label rows (skip)
    if pu in _ALL_TOP:
        return ""
    return f"Omega {p}"


def _ctrl_name(raw_product, sub_cat):
    """Generate meaningful CTRL/MAGNA product display name."""
    p = _clean_val(raw_product).strip()
    if not p:
        return ""
    pu = p.upper().strip()
    # Skip top-level headers
    if pu in _ALL_TOP or "STOCK LIST" in pu:
        return ""
    # CTRL kit items — keep as-is
    if sub_cat == "CTRL KIT":
        return p.strip()
    # NANO PAINT items
    if sub_cat == "NANO PAINT":
        if pu.startswith("NANO"):
            return p
        return f"Nano Paint {p}"
    # MAGNA items — prefix with Magna
    if sub_cat == "MAGNA":
        if pu.startswith("MAGNA"):
            return p
        return f"Magna {p}"
    # TLV Repair Kit items — keep as-is (meaningful names)
    if sub_cat == "TLV REPAIR KIT":
        return p.strip()
    # Default
    return p


def _tlv_name(raw_product, sub_cat):
    """Generate TLV / VELPLEX product display name."""
    p = _clean_val(raw_product).strip()
    if not p:
        return ""
    pu = p.upper().strip()
    if pu in _ALL_TOP or "VELPLEX" == pu:
        return ""
    return p


def _parse_stock_sheet(filepath) -> pd.DataFrame:
    """Parse 3-section side-by-side stock layout from Excel."""
    raw = pd.read_excel(filepath, sheet_name="Stock", header=None)
    nrows = len(raw)

    # ── Find header row and category row ─────────────────────
    col_row = None   # row: Product|Pack|Grade|Qty|Dispatch|Bal.Qty
    cat_row = None   # row: OMEGA | CTRL | TLV

    for i in range(min(8, nrows)):
        vals_u = [str(v).strip().upper() for v in raw.iloc[i].values if _clean_val(v)]
        if "PRODUCT" in vals_u and ("PACK" in vals_u or "QTY" in vals_u):
            col_row = i
        if "OMEGA" in vals_u and "CTRL" in vals_u:
            cat_row = i

    if col_row is None or cat_row is None:
        return pd.DataFrame()

    data_start = max(col_row, cat_row) + 1

    # ── Section boundaries ────────────────────────────────────
    # OMEGA: cols 0-5, CTRL: cols 6-11, TLV: cols 12-16
    omega_cols = {"product": 0, "pack": 1, "grade": 2, "qty": 3, "dispatched": 4, "balance": 5}
    ctrl_cols  = {"product": 6, "pack": 7, "grade": 8, "qty": 9, "dispatched": 10, "balance": 11}
    tlv_cols   = {"product": 12, "size": 13, "qty": 14, "dispatched": 15, "balance": 16}

    rows = []

    omega_subcat   = "GREASE & OIL"
    ctrl_subcat    = "CTRL KIT"
    tlv_subcat     = "STEAM TRAP"
    last_ctrl_prod = ""  # for inheriting product name on blank rows in CTRL/MAGNA

    for ri in range(data_start, nrows):
        row = raw.iloc[ri].values

        def rcell(ci):
            return row[ci] if ci < len(row) else None

        # ── OMEGA section ──────────────────────────────────────
        omega_raw = _clean_val(rcell(omega_cols["product"]))
        if omega_raw:
            omega_upper = omega_raw.upper().strip()
            if omega_upper in _OMEGA_SUBCATS:
                omega_subcat = omega_raw.upper().strip()
            elif omega_upper not in _ALL_TOP:
                name = _omega_name(omega_raw, omega_subcat)
                if name:
                    qty     = _to_float(rcell(omega_cols["qty"]))
                    disp    = _to_float(rcell(omega_cols["dispatched"]))
                    balance = _to_float(rcell(omega_cols["balance"]))
                    if balance == 0 and qty > 0:
                        balance = qty - disp
                    pack  = _clean_val(rcell(omega_cols["pack"]))
                    grade = _clean_val(rcell(omega_cols["grade"]))
                    rows.append({
                        "category":     "OMEGA",
                        "sub_category": omega_subcat,
                        "product_name": name,
                        "pack":         pack,
                        "grade":        grade,
                        "size":         "",
                        "qty_in":       qty,
                        "dispatched":   disp,
                        "current_stock": balance,
                    })

        # ── CTRL section ──────────────────────────────────────
        ctrl_raw     = _clean_val(rcell(ctrl_cols["product"]))
        ctrl_qty_raw = rcell(ctrl_cols["qty"])
        ctrl_bal_raw = rcell(ctrl_cols["balance"])
        ctrl_upper   = ctrl_raw.upper().strip() if ctrl_raw else ""
        ctrl_stripped = ctrl_upper.lstrip()

        # Sub-cat header = product name present BUT qty AND balance are BOTH NaN/None
        import math
        def _isnan(v):
            try: return v is None or (isinstance(v, float) and math.isnan(v))
            except: return False

        ctrl_is_header = _isnan(ctrl_qty_raw) and _isnan(ctrl_bal_raw)

        if ctrl_is_header and ctrl_raw:
            # Detect sub-category from header label
            if "TLV - REPAIR KIT" in ctrl_stripped or "TLV-REPAIR KIT" in ctrl_stripped:
                ctrl_subcat = "TLV REPAIR KIT"
            elif ctrl_upper in ("NANO PAINT",):
                ctrl_subcat = "NANO PAINT"
            elif ctrl_upper.startswith("MAGNA"):
                ctrl_subcat = "MAGNA"
            elif ctrl_upper == "CTRL" or ctrl_upper.startswith("CTRL "):
                ctrl_subcat = "CTRL KIT"
            # else: just a blank separator or unknown → keep current subcat
        elif ctrl_raw or (not ctrl_raw and ctrl_subcat == "MAGNA"):
            # Product row
            if not ctrl_raw and ctrl_subcat == "MAGNA":
                ctrl_raw = last_ctrl_prod  # inherit for blank-product MAGNA rows

            if ctrl_raw:
                name = _ctrl_name(ctrl_raw, ctrl_subcat)
                if name:
                    qty     = _to_float(ctrl_qty_raw)
                    disp    = _to_float(rcell(ctrl_cols["dispatched"]))
                    balance = _to_float(ctrl_bal_raw)
                    if balance == 0 and qty > 0:
                        balance = qty - disp
                    pack  = _clean_val(rcell(ctrl_cols["pack"]))
                    grade = _clean_val(rcell(ctrl_cols["grade"]))
                    unit  = grade if grade else pack if pack else ""

                    if ctrl_subcat == "TLV REPAIR KIT":
                        cat = "TLV"
                    elif ctrl_subcat in ("CTRL KIT", "NANO PAINT"):
                        cat = "CTRL"
                    else:
                        cat = "MAGNA"

                    rows.append({
                        "category":      cat,
                        "sub_category":  ctrl_subcat,
                        "product_name":  name,
                        "pack":          pack,
                        "grade":         grade,
                        "size":          unit,
                        "qty_in":        qty,
                        "dispatched":    disp,
                        "current_stock": balance,
                    })
                    if ctrl_raw and _clean_val(ctrl_raw):
                        last_ctrl_prod = ctrl_raw

        # ── TLV section ───────────────────────────────────────
        tlv_raw = _clean_val(rcell(tlv_cols["product"]))
        # Check for VELPLEX header in the size column too (col 14 = index 14)
        maybe_velplex = _clean_val(rcell(14)) if len(row) > 14 else ""
        if maybe_velplex.upper().strip() == "VELPLEX":
            tlv_subcat = "VELPLEX"

        if tlv_raw:
            tlv_upper = tlv_raw.upper().strip()
            if tlv_upper == "VELPLEX":
                tlv_subcat = "VELPLEX"
            elif tlv_upper in _ALL_TOP or "STOCK LIST" in tlv_upper:
                pass
            else:
                name = _tlv_name(tlv_raw, tlv_subcat)
                if name:
                    qty     = _to_float(rcell(tlv_cols["qty"]))
                    disp    = _to_float(rcell(tlv_cols["dispatched"]))
                    balance = _to_float(rcell(tlv_cols["balance"]))
                    if balance == 0 and qty > 0:
                        balance = qty - disp
                    size = _clean_val(rcell(tlv_cols["size"]))
                    cat  = "VELPLEX" if tlv_subcat == "VELPLEX" else "TLV"
                    rows.append({
                        "category":     cat,
                        "sub_category": tlv_subcat,
                        "product_name": name,
                        "pack":         size,
                        "grade":        "",
                        "size":         size,
                        "qty_in":       qty,
                        "dispatched":   disp,
                        "current_stock": balance,
                    })

    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["product_name"] = df["product_name"].str.strip()
    df = df[df["product_name"].str.len() > 0].reset_index(drop=True)
    return df


def _parse_dispatch_sheet(filepath) -> pd.DataFrame:
    """Parse Billing & Dispatch sheet — handles month separator rows."""
    try:
        xl  = pd.ExcelFile(filepath)
        sht = next((s for s in xl.sheet_names
                    if "dispatch" in s.lower() or "billing" in s.lower()), None)
        if not sht:
            return pd.DataFrame()

        raw = xl.parse(sht, header=None)

        # Find header row
        header_row = 0
        for i in range(min(5, len(raw))):
            vals = [str(v).strip().lower() for v in raw.iloc[i].values if pd.notna(v)]
            if any(k in " ".join(vals) for k in ["inv", "customer", "product", "sl"]):
                header_row = i
                break

        df = xl.parse(sht, header=header_row)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)
        df.reset_index(drop=True, inplace=True)

        rename = {}
        for col in df.columns:
            cl = col.lower().replace(" ", "").replace(".", "")
            if "slno" in cl:              rename[col] = "sl_no"
            elif "invdate" in cl:         rename[col] = "inv_date"
            elif "invno" in cl:           rename[col] = "inv_no"
            elif "customer" in cl:        rename[col] = "customer"
            elif "place" in cl:           rename[col] = "delivery_place"
            elif col.strip().lower() == "product": rename[col] = "product"
            elif col.strip().lower() == "qty":     rename[col] = "qty"
            elif "courier" in cl:         rename[col] = "courier"
            elif "dktno" in cl:           rename[col] = "dkt_no"
            elif "dktdt" in cl:           rename[col] = "dkt_date"
            elif "deliverydt" in cl or "delivdt" in cl: rename[col] = "delivery_date"
            elif "remark" in cl:          rename[col] = "remarks"

        df.rename(columns=rename, inplace=True)

        # Remove separator rows (month headers like "2026-APRIL", non-numeric sl_no)
        if "sl_no" in df.columns:
            df = df[pd.to_numeric(df["sl_no"], errors="coerce").notna()].copy()

        if "customer" in df.columns:
            df["customer"] = df["customer"].astype(str).str.strip()
            df = df[df["customer"].str.len() > 2]
            df = df[~df["customer"].str.lower().str.match(r'^(customer|nan|sl\.no)')]

        # Clean string columns
        for col in df.columns:
            if col not in ("qty", "sl_no"):
                try:
                    df[col] = df[col].astype(str).str.strip()
                    df[col] = df[col].replace({"nan": "", "None": "", "NaT": ""})
                except:
                    pass

        # qty: extract numeric part from "20 Kgs", "05 Nos" etc.
        if "qty" in df.columns:
            df["qty_display"] = df["qty"].astype(str).str.strip().replace("nan", "")
            qty_num = df["qty"].astype(str).str.extract(r'(\d+\.?\d*)')[0]
            df["qty"] = pd.to_numeric(qty_num, errors="coerce").fillna(0)
        else:
            df["qty"] = 0
            df["qty_display"] = ""

        # Parse inv_date for sorting
        if "inv_date" in df.columns:
            df["inv_date"] = pd.to_datetime(df["inv_date"], dayfirst=True, errors="coerce")

        df["sheet_name"] = sht
        return df.reset_index(drop=True)

    except Exception as e:
        print(f"Dispatch parse error: {e}")
        return pd.DataFrame()


def _tally_stock_available() -> bool:
    try:
        from agent_core.tally_history.store import get_tally_historical_store

        return bool(get_tally_historical_store().list_all("stock_item_current"))
    except Exception:  # noqa: BLE001 — availability check must never raise
        return False


def _load_stock_from_tally() -> pd.DataFrame:
    """Owner decision (2026-11-05) — Tally-only mode. One row per real
    Tally stock item, mapped onto this loader's own historical column
    names where a real Tally equivalent exists: product_name, category
    (Tally's own real stock-group business_unit —
    business_unit_classification.py, the SAME classifier sales/
    purchase inventory lines already use, not a new scheme), current_stock
    (Tally's own signed closing balance — kept signed, more honest than
    assuming stock is never negative), value (closing_value).

    Fields Tally genuinely has no equivalent for — sub_category, pack,
    grade, qty_in, dispatched (confirmed in an earlier phase: Tally's
    own stock snapshot is a point-in-time snapshot, not a qty-in/
    qty-out ledger) — are left absent, never invented or guessed from
    the product name string.

    Source fixed (Phase B, Tally Full Accuracy, 2026-12-05) — this used
    to read the stored `stock_item_current` entity (built from the
    StockItem OBJECT's own $ClosingBalance), which
    agent_core/stock_intelligence/tally_stock_reconciliation.py's own
    investigation proved returns a stale figure against real data
    ("OMEGA 65 5KG" read 5.00 KGS here while Tally's own Stock Summary
    screen showed 185.00 KGS at the same moment). Now reads Tally's own
    live Stock Summary report instead (same source that module already
    proved correct), via build_stock_summary_from_live_report(). This is
    still only the fallback used before any stock manager report has
    ever been received — see _load_stock_from_stock_manager_report()'s
    own docstring for why that report stays the PRIMARY source once one
    exists; unaffected by this fix."""
    if not _tally_stock_available():
        return pd.DataFrame()

    from agent_core.tally_history.stock_summary import build_stock_summary_from_live_report

    summary = build_stock_summary_from_live_report()
    rows = [
        {
            "product_name": item["product_name"],
            "category": item["business_unit"],
            "current_stock": item["current_stock"],
            "value": item["value"],
            "is_service_item": item["is_service_item"],
        }
        for item in summary["items"]
    ]
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def _load_stock_from_stock_manager_report() -> pd.DataFrame:
    """Owner decision (2026-11-10) — MASTER TASK v3, Stock Manager Excel
    ingestion STEP 2: the stock manager's daily Excel report (manju@
    permaweld.com) is now the PRIMARY source for current stock QUANTITY
    everywhere (dashboard, /stock, Smart Stock, JARVIS, alerts) — Tally's
    own stock_item_current was found to drift from the real physical
    count (reference/STOCK_MANAGER_INGESTION_PROGRESS.md's OMEGA 85 5KG
    240-vs-350 example). Stock VALUE is unaffected — get_stock_summary()
    below still sources total_value from Tally's Stock Summary report
    regardless of which quantity source this function feeds it."""
    try:
        from agent_core.stock_manager_reports.store import get_stock_report_store
    except Exception:  # noqa: BLE001 — availability check must never raise
        return pd.DataFrame()

    report = get_stock_report_store().get_latest_report()
    if report is None:
        return pd.DataFrame()

    rows = []
    for item in report.get("items", []):
        name = item.get("tally_item_name") or item.get("excel_label")
        if not name:
            continue
        rows.append({
            "product_name": name,
            "category": item.get("business_unit") or "UNCLASSIFIED",
            "sub_category": item.get("sub_group") or "",
            "pack": item.get("pack") or "",
            "grade": item.get("grade") or "",
            "size": item.get("size") or "",
            "qty_in": item.get("opening_qty", 0.0),
            "dispatched": item.get("dispatched_qty", 0.0),
            "current_stock": item.get("current_qty", 0.0),
            "is_service_item": bool(item.get("is_service_item")),
        })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def get_stock_quantity_freshness() -> dict:
    """The freshness badge ("Stock report: <date>") for whichever stock
    manager Excel report load_stock_data() is currently using as its
    quantity source — amber past 24h, red past 7 days, "unavailable"
    (never a fabricated date) if none has ever been received, even when
    Tally/archived-Excel stock is being shown as a bootstrapping
    fallback in that case."""
    from agent_core.stock_manager_reports.freshness import compute_freshness, no_report_freshness

    try:
        from agent_core.stock_manager_reports.store import get_stock_report_store
        from datetime import date as _date

        report = get_stock_report_store().get_latest_report()
        if report is None:
            return no_report_freshness()
        return compute_freshness(_date.fromisoformat(report["report_date"]), report.get("ingested_at"))
    except Exception:  # noqa: BLE001 — a badge must never raise and break the page
        return no_report_freshness()


def load_stock_data(force_relearn: bool = False) -> pd.DataFrame:
    global _cache
    if "stock" in _cache and not force_relearn:
        return _cache["stock"]

    # Owner decision (2026-11-10) — see _load_stock_from_stock_manager_
    # report()'s own docstring. Used whenever a report has EVER been
    # received, however old — never silently swapped back to Tally just
    # because today's report hasn't arrived (the freshness badge above
    # communicates staleness instead). Falls back to Tally, then the
    # now-superseded "Tally-only mode" owner decision of 2026-11-05, then
    # the archived Excel register, ONLY for the bootstrapping period
    # before any stock manager report has ever been ingested at all.
    from utils.data_source_mode import is_tally_only

    report_df = _load_stock_from_stock_manager_report()
    if not report_df.empty:
        _cache["stock"] = report_df
        return report_df

    tally_df = _load_stock_from_tally()
    if not tally_df.empty:
        _cache["stock"] = tally_df
        # Deliberately does NOT touch _cache["dispatch"] here — the real
        # dispatch log (data/dispatch_log.json-backed sheet, read via
        # get_dispatch_df() below) is genuinely app-only data with no
        # Tally equivalent (Step 1h) and must keep working regardless of
        # which source stock itself comes from. An earlier version of
        # this fix wrongly cleared it to empty here, which silently
        # broke agent_core/stock_intelligence/product_intelligence.py's
        # movement classification (caught by its own test suite).
        return tally_df
    if is_tally_only():
        return pd.DataFrame()

    return _load_stock_data_from_excel()


def _load_stock_data_from_excel() -> pd.DataFrame:
    """The original Excel-sheet reader, unchanged — kept as its own
    named function (not inlined into load_stock_data()) so
    agent_core/data_accuracy/service.py::check_stock() can call it
    directly instead of the now Tally-first load_stock_data(); that
    check exists specifically to compare the app's Excel figure against
    Tally's, so it must not start comparing Tally against itself. Same
    precedent as check_sales()/check_outstanding()."""
    global _cache
    files = _get_files()
    if not files:
        print(f"No stock files in {STOCK_DIR}")
        return pd.DataFrame()

    all_stock    = []
    all_dispatch = []

    for filepath in files:
        print(f"\nLoading: {os.path.basename(filepath)}")
        try:
            df_s = _parse_stock_sheet(filepath)
            if not df_s.empty:
                all_stock.append(df_s)
                print(f"  [OK] Stock: {len(df_s)} products")
                if "category" in df_s.columns:
                    for cat, grp in df_s.groupby("category"):
                        bal = grp["current_stock"].sum() if "current_stock" in grp.columns else 0
                        print(f"     {cat}: {len(grp)} products | Balance: {bal:,.0f}")
        except Exception as e:
            print(f"  [ERR] Stock error: {e}")
            import traceback; traceback.print_exc()

        try:
            df_d = _parse_dispatch_sheet(filepath)
            if not df_d.empty:
                all_dispatch.append(df_d)
                print(f"  [OK] Dispatch: {len(df_d)} rows")
        except Exception as e:
            print(f"  [ERR] Dispatch error: {e}")

    if all_stock:
        stock_df = pd.concat(all_stock, ignore_index=True)
        stock_df = stock_df.loc[:, ~stock_df.columns.duplicated()].reset_index(drop=True)
        disp_df  = pd.concat(all_dispatch, ignore_index=True) if all_dispatch else pd.DataFrame()
        _cache["stock"]    = stock_df
        _cache["dispatch"] = disp_df
        return stock_df

    return pd.DataFrame()


def get_combined_stock_df() -> pd.DataFrame:
    return load_stock_data()


def _load_dispatch_only_from_excel() -> pd.DataFrame:
    """Loads ONLY the dispatch sheets — never touches _cache["stock"].
    The dispatch log is genuinely app-only data with no Tally
    equivalent (Step 1h, 2026-11-05), so it must keep working from its
    real Excel source regardless of whether load_stock_data() itself is
    currently serving Tally or Excel-sourced stock. Separate from
    _load_stock_data_from_excel() (which also populates _cache["stock"]
    as a side effect — calling that from here would wrongly clobber a
    Tally-sourced stock cache with the Excel one)."""
    global _cache
    all_dispatch = []
    for filepath in _get_files():
        try:
            df_d = _parse_dispatch_sheet(filepath)
            if not df_d.empty:
                all_dispatch.append(df_d)
        except Exception as e:
            print(f"  [ERR] Dispatch error: {e}")
    disp_df = pd.concat(all_dispatch, ignore_index=True) if all_dispatch else pd.DataFrame()
    _cache["dispatch"] = disp_df
    return disp_df


def get_dispatch_df() -> pd.DataFrame:
    global _cache
    if "dispatch" not in _cache:
        _load_dispatch_only_from_excel()
    return _cache.get("dispatch", pd.DataFrame())


def get_product_list(category: str = None) -> list:
    df = load_stock_data()
    if df.empty or "product_name" not in df.columns:
        return []
    if category and "category" in df.columns:
        df = df[df["category"].str.upper() == category.upper()]
    return sorted(df["product_name"].dropna().unique().tolist())


# RBAC audit fix (2026-11-19, Fix 1) — a quantity-only "is this item
# available" view for roles that build quotations/tenders (desk1/desk2)
# but must never see inventory value/valuation: item name, current
# quantity, and unit only. Deliberately a SEPARATE function from
# get_product_details() above (which also carries qty_in/dispatched —
# fine for md/desk4's own detail lookup, but more than this view needs)
# and never touches total_value/get_stock_summary()'s category
# aggregates at all. See server/src/routes/stock.routes.ts's own
# role-based dispatch between this and the full get_product_list().
def get_product_availability(category: str = None) -> list:
    df = load_stock_data()
    if df.empty or "product_name" not in df.columns:
        return []
    if category and "category" in df.columns:
        df = df[df["category"].str.upper() == category.upper()]
    df = df.dropna(subset=["product_name"]).sort_values("product_name")
    out = []
    seen = set()
    for _, r in df.iterrows():
        name = str(r.get("product_name", "")).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        unit = str(r.get("size") or r.get("pack") or "")
        out.append({
            "item": name,
            "qty": float(r.get("current_stock", 0) or 0),
            "unit": unit,
        })
    return out


def get_product_details(product_name: str) -> dict:
    df = load_stock_data()
    if df.empty or "product_name" not in df.columns:
        return {}
    row = df[df["product_name"].str.lower() == product_name.lower()]
    if row.empty:
        row = df[df["product_name"].str.lower().str.contains(product_name.lower(), na=False)]
    if row.empty:
        return {}
    r = row.iloc[0]
    return {
        "product_name":  str(r.get("product_name", "")),
        "category":      str(r.get("category", "")),
        "sub_category":  str(r.get("sub_category", "")),
        "unit":          str(r.get("size", r.get("pack", ""))),
        "pack":          str(r.get("pack", "")),
        "grade":         str(r.get("grade", "")),
        "current_stock": float(r.get("current_stock", 0)),
        "qty_in":        float(r.get("qty_in", 0)),
        "dispatched":    float(r.get("dispatched", 0)),
    }


def _tally_authoritative_stock_value() -> float | None:
    """Owner decision (2026-11-05) — STEP 2/3. get_stock_summary()'s
    total_value below used to be summed from individual stock items
    (the same "rebuild a total from records" pattern already found
    unreliable for Sundry Debtors/Creditors). STEP 3's investigation
    found the Balance Sheet/P&L's "Closing Stock" line is not correctly
    date-scoped at all (confirmed live: identical value for 31-Mar-2026
    and today, despite ~7 months of real activity) — the plain, non-
    exploded "Stock Summary" REPORTNAME IS reliably date-scoped
    (confirmed: Rs 1,81,29,429.20 as of 31-Mar-2026 vs Rs 54,33,694.46
    as of 9-Oct-2026/today). tally_mcp.get_stock_summary_total_value()
    is that one — the SAME function agent_core/agents/
    _shared_inventory_data.py::_tally_closing_stock_group_total() and
    smart_accounts.py::_stock_movement_note() both already use, so the
    dashboard/`/stock` route now shows the identical authoritative
    figure JARVIS and the STEP 3 P&L annotation already show. Returns
    None on any failure (never fabricates a value) — the caller falls
    back to the item-level sum."""
    try:
        import tally_mcp
        from datetime import date as _date

        today = _date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        from_date = f"{fy_start_year}-04-01"
        to_date = today.strftime("%Y-%m-%d")
        result = tally_mcp.get_stock_summary_total_value(from_date, to_date)
        if result.get("status") != "success":
            return None
        return result.get("total_value")
    except Exception:  # noqa: BLE001
        return None


def _quantity_source_label() -> str:
    try:
        from agent_core.stock_manager_reports.store import get_stock_report_store

        if get_stock_report_store().get_latest_report() is not None:
            return "stock_manager_report"
    except Exception:  # noqa: BLE001
        pass
    return "tally_stock_item_current" if _tally_stock_available() else "archived_excel_register"


def get_stock_summary() -> dict:
    df = load_stock_data()
    quantity_source = _quantity_source_label()
    quantity_freshness = get_stock_quantity_freshness()
    if df.empty:
        return {"total_products": 0, "total_value": 0, "low_stock": 0,
                "out_of_stock": 0, "categories": {},
                "quantity_source": quantity_source, "quantity_freshness": quantity_freshness}

    # MASTER TASK v3, Item 6 (2026-11-10): physical-stock counts/value must
    # exclude service items (Tally's real "Services" group, plus the
    # reference/SERVICE_ITEMS.json override list) — this df carries
    # is_service_item on the Tally path (see _load_stock_from_tally above)
    # but had no filter here, so the real bug was oos/low/value counting
    # survey/audit/demo/maintenance charges as physical stock. The Excel
    # path has no is_service_item column at all (never had group data to
    # classify by) — unchanged, same honest "no equivalent" gap already
    # documented elsewhere in this file.
    physical_df = df[~df["is_service_item"]] if "is_service_item" in df.columns else df

    cs = pd.to_numeric(physical_df.get("current_stock", pd.Series(dtype=float)), errors="coerce").fillna(0)
    oos = int((cs <= 0).sum())
    low = int(((cs > 0) & (cs < 5)).sum())
    # Owner decision (2026-11-05) — AUTHORITATIVE total_value now comes
    # from Tally's own (correctly date-scoped) Stock Summary report —
    # see _tally_authoritative_stock_value() above — never rebuilt from
    # individual item records. Falls back to the item-level sum only if
    # that report call fails; still 0 for the Excel path (no "value"
    # column there), which is honest — it never had a real value figure.
    item_level_sum = float(pd.to_numeric(physical_df["value"], errors="coerce").fillna(0).sum()) if "value" in physical_df.columns else 0
    authoritative = _tally_authoritative_stock_value()
    total_value = authoritative if authoritative is not None else item_level_sum

    categories = {}
    if "category" in df.columns:
        for cat, grp in df.groupby("category"):
            bal  = float(pd.to_numeric(grp["current_stock"], errors="coerce").fillna(0).sum())
            oos_c = int((pd.to_numeric(grp["current_stock"], errors="coerce").fillna(0) <= 0).sum())
            subcats = {}
            if "sub_category" in grp.columns:
                for sc, sg in grp.groupby("sub_category"):
                    sc_bal = float(pd.to_numeric(sg["current_stock"], errors="coerce").fillna(0).sum())
                    subcats[str(sc)] = {"count": len(sg), "balance": sc_bal}
            categories[str(cat)] = {
                "count":      len(grp),
                "total_bal":  bal,
                "out_of_stock": oos_c,
                "sub_categories": subcats,
            }

    return {
        "total_products": len(df),
        "physical_product_count": len(physical_df),
        "service_item_count": len(df) - len(physical_df),
        "total_value":    total_value,
        "low_stock":      low,
        "out_of_stock":   oos,
        "categories":     categories,
        "value_source": "tally_stock_summary" if authoritative is not None else "item_level_fallback",
        "item_level_sum": item_level_sum,
        "reconciliation_diff": (total_value - item_level_sum) if authoritative is not None else None,
        "quantity_source": quantity_source,
        "quantity_freshness": quantity_freshness,
    }


def update_stock_dispatch(product_name: str, quantity: float, reference: str = "") -> bool:
    try:
        log = []
        if os.path.exists(DISPATCH_LOG):
            with open(DISPATCH_LOG) as f:
                log = json.load(f)
        log.append({
            "date":         datetime.now().strftime("%Y-%m-%d %H:%M"),
            "product_name": product_name,
            "quantity":     quantity,
            "reference":    reference,
            "type":         "dispatch",
        })
        with open(DISPATCH_LOG, "w") as f:
            json.dump(log, f, indent=2)
        global _cache
        _cache = {}
        return True
    except Exception as e:
        print(f"Dispatch log error: {e}")
        return False


def reset_cache(relearn: bool = False):
    global _cache
    _cache = {}


if __name__ == "__main__":
    print("=== Permaweld Stock Loader ===\n")
    df = load_stock_data()
    print(f"\nTotal: {len(df)} products")
    if not df.empty:
        print(f"Columns: {df.columns.tolist()}")
        if "category" in df.columns:
            print("\nBy Category:")
            for cat, grp in df.groupby("category"):
                bal = grp["current_stock"].sum() if "current_stock" in grp.columns else 0
                print(f"  {cat}: {len(grp)} products | Balance: {bal:,.1f}")
                if "sub_category" in grp.columns:
                    for sc, sg in grp.groupby("sub_category"):
                        sb = sg["current_stock"].sum()
                        print(f"      [{sc}]: {len(sg)} products | {sb:,.1f}")
        print("\nSample products:")
        cols = [c for c in ["product_name", "category", "sub_category", "pack",
                             "grade", "size", "qty_in", "current_stock"] if c in df.columns]
        print(df[cols].head(20).to_string())

    print("\n--- Dispatch Sheet ---")
    dd = get_dispatch_df()
    print(f"Dispatch rows: {len(dd)}")
    if not dd.empty:
        print(dd.head(5).to_string())
