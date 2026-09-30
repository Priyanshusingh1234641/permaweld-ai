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
    try:
        xl = pd.ExcelFile(SALES_FILE)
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
    _CAT_KW = ["OMEGA","MAGNA","TLV","CTRL","VALV","SERVICE","FINALLOY","FSV","FCV",
               "NANO","ZETA","ADDITIVE","VELPLEX","AUDIT","THERMOGRAPHY","CHARGES"]
    if "product" in valid.columns:
        def _get_cat(p):
            pu = str(p).upper().strip()
            for kw in _CAT_KW:
                if kw in pu:
                    return kw
            return "OTHER"
        valid["product_category"] = valid["product"].apply(_get_cat)

    valid.reset_index(drop=True, inplace=True)
    return valid


def load_register_by_year(year: str) -> pd.DataFrame:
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


def load_all_years() -> pd.DataFrame:
    dfs = [load_register_by_year(y) for y in get_available_years()]
    dfs = [d for d in dfs if not d.empty]
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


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