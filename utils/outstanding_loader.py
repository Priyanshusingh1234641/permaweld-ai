"""
Permaweld Outstanding Data Loader
Sheet 1: Client-wise outstanding with aging
Sheet 2: Category-wise pivot summary
"""
import pandas as pd
import os

OUTSTANDING_FILE = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk3_accounts/outstanding_data.xlsx"

_outstanding_cache = None

def load_outstanding() -> dict:
    global _outstanding_cache
    if _outstanding_cache is not None:
        return _outstanding_cache

    if not os.path.exists(OUTSTANDING_FILE):
        print(f"Outstanding file not found: {OUTSTANDING_FILE}")
        return {"sheet1": pd.DataFrame(), "sheet2": pd.DataFrame()}

    try:
        xl = pd.ExcelFile(OUTSTANDING_FILE)

        # ── Sheet 1 — Client-wise ──
        df1 = xl.parse(xl.sheet_names[0], header=0)  # Row 1 = index 0 (true header row)
        df1 = df1.dropna(how="all")

        # Rename columns
        col_map = {}
        for col in df1.columns:
            c = str(col).strip().lower()
            if "party" in c or "name" in c:              col_map[col] = "client_name"
            elif "po order" in c or "po no" in c:        col_map[col] = "po_number"
            elif "po date" in c:                          col_map[col] = "po_date"
            elif c == "pending":                          col_map[col] = "total_outstanding"
            elif "due date" in c:                         col_map[col] = "due_date"
            elif "< 30" in c or "30 days" in c.replace(" ",""):  col_map[col] = "days_0_30"
            elif "30 to 60" in c:                         col_map[col] = "days_30_60"
            elif "60 to 90" in c:                         col_map[col] = "days_60_90"
            elif "90 to 180" in c:                        col_map[col] = "days_90_180"
            elif "180 to 360" in c:                       col_map[col] = "days_180_360"
            elif "> 360" in c:                            col_map[col] = "days_360_plus"
            elif "due on" in c:                           col_map[col] = "due_on"

        df1 = df1.rename(columns=col_map)
        df1 = df1.loc[:, ~df1.columns.duplicated()]  # remove duplicate cols after rename

        # Remove total/grand total rows
        if "client_name" in df1.columns:
            df1 = df1[df1["client_name"].notna()]
            df1 = df1[~df1["client_name"].astype(str).str.lower().str.contains(
                "grand total|total", na=False
            )]

        # Numeric columns
        num_cols = ["total_outstanding","days_0_30","days_30_60","days_60_90",
                    "days_90_180","days_180_360","days_360_plus"]
        for col in num_cols:
            if col in df1.columns:
                df1[col] = pd.to_numeric(
                    df1[col].astype(str).str.replace(",","").str.replace("₹","").str.strip(),
                    errors="coerce"
                ).fillna(0)

        # Aging category
        if "days_360_plus" in df1.columns and "days_180_360" in df1.columns:
            df1["aging_category"] = df1.apply(lambda r:
                "Critical (>360 days)" if r.get("days_360_plus",0)>0
                else "High (180-360 days)" if r.get("days_180_360",0)>0
                else "Medium (90-180 days)" if r.get("days_90_180",0)>0
                else "Low (60-90 days)" if r.get("days_60_90",0)>0
                else "Normal (<60 days)", axis=1
            )

        # ── Sheet 2 — Category-wise ──
        df2 = pd.DataFrame()
        if len(xl.sheet_names) > 1:
            # Pehle bina header ke padhte hain
            df2_raw = xl.parse(xl.sheet_names[1], header=None)
            df2_raw = df2_raw.dropna(how="all")

            # Find the "Row Labels" row — that is the actual header
            header_row = None
            for i, row in df2_raw.iterrows():
                row_vals = [str(v).strip().lower() for v in row.values if str(v).strip() != "nan"]
                if any("row label" in v or "category" in v for v in row_vals):
                    header_row = i
                    break

            if header_row is not None:
                # Header row ke baad ka data lo
                df2 = xl.parse(xl.sheet_names[1], header=header_row)
                df2 = df2.dropna(how="all")
                # Remove empty/None columns
                df2 = df2.dropna(axis=1, how="all")
                df2.columns = [str(c).strip() for c in df2.columns]
                # First column rename to category
                df2 = df2.rename(columns={df2.columns[0]: "category"})
                # Remove grand total row
                df2 = df2[~df2["category"].astype(str).str.lower().str.contains("grand total|nan", na=False)]
                df2 = df2[df2["category"].notna()]
            else:
                # Fallback — try last few rows
                df2 = xl.parse(xl.sheet_names[1])
                df2 = df2.dropna(how="all").dropna(axis=1, how="all")

        _outstanding_cache = {"sheet1": df1, "sheet2": df2}
        print(f"Outstanding loaded: {len(df1)} clients")
        if not df2.empty:
            print(f"Category summary: {len(df2)} categories")
        return _outstanding_cache

    except Exception as e:
        print(f"Outstanding load error: {e}")
        return {"sheet1": pd.DataFrame(), "sheet2": pd.DataFrame()}


def reset_cache() -> None:
    """Phase 55 — this loader previously had no way to invalidate
    `_outstanding_cache` short of restarting the process (stock_loader.py
    and tender_loader.py already had their own `reset_cache()`; this one
    did not). Added so a real, detected change to `outstanding_data.xlsx`
    can actually be picked up by the live running service — mirrors the
    exact `global _cache = None`-style reset every other loader in this
    module set already uses."""
    global _outstanding_cache
    _outstanding_cache = None


def get_outstanding_summary() -> dict:
    data = load_outstanding()
    df = data["sheet1"]
    if df.empty:
        return {"total_outstanding":0,"critical_clients":0,"high_risk_clients":0}

    total = df["total_outstanding"].sum() if "total_outstanding" in df.columns else 0
    critical = len(df[df.get("aging_category","")=="Critical (>360 days)"]) if "aging_category" in df.columns else 0
    high     = len(df[df.get("aging_category","")=="High (180-360 days)"]) if "aging_category" in df.columns else 0

    return {
        "total_outstanding": total,
        "critical_clients":  critical,
        "high_risk_clients": high,
        "total_clients":     len(df),
    }


if __name__ == "__main__":
    data = load_outstanding()
    df = data["sheet1"]
    if not df.empty:
        print("\nColumns:", df.columns.tolist())
        print("\nSample:")
        print(df.head(5).to_string())
        print("\nSummary:", get_outstanding_summary())
    df2 = data["sheet2"]
    if not df2.empty:
        print("\nCategory Summary:")
        print(df2.to_string())