"""
Permaweld Billing Data Loader — Updated
Multiple files support:
- billing_data.xlsx
- billing_data2024-25.xlsx
- billing_data2025-26.xlsx (future)
Auto detects all billing_data*.xlsx files
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
import os
import glob

BILLING_DIR  = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts"
BILLING_FILE = os.path.join(BILLING_DIR, "billing_data.xlsx")

# Month sheet names
MONTH_SHEETS = [
    "April", "May", "June", "July", "August", "September",
    "October", "November", "December", "January", "February", "March"
]


def _get_all_billing_files() -> list:
    """Auto detect all billing_data*.xlsx files"""
    files = []

    # Main file
    if os.path.exists(BILLING_FILE):
        files.append(BILLING_FILE)

    # Year-wise files — billing_data2024-25.xlsx etc.
    pattern = os.path.join(BILLING_DIR, "billing_data*.xlsx")
    for f in sorted(glob.glob(pattern)):
        if f != BILLING_FILE and f not in files:
            files.append(f)

    print(f"Found billing files: {[os.path.basename(f) for f in files]}")
    return files


def _parse_billing_file(filepath: str) -> pd.DataFrame:
    """Parse one billing Excel file — all month sheets"""
    if not os.path.exists(filepath):
        return pd.DataFrame()

    xl       = pd.ExcelFile(filepath)
    all_data = []
    fname    = os.path.basename(filepath)

    # Extract year from filename
    # billing_data2024-25.xlsx → "2024-25"
    # billing_data.xlsx → "2023-24" (default)
    year_tag = "2023-24"
    if "2024-25" in fname: year_tag = "2024-25"
    elif "2025-26" in fname: year_tag = "2025-26"
    elif "2026-27" in fname: year_tag = "2026-27"
    elif "2022-23" in fname: year_tag = "2022-23"

    available = xl.sheet_names

    for month in MONTH_SHEETS:
        sheet = None
        for s in available:
            if month.lower() in s.lower():
                sheet = s
                break
        if not sheet:
            continue

        try:
            df = xl.parse(sheet, header=6)
            df = df.dropna(how="all")

            # Rename columns
            col_map = {}
            for col in df.columns:
                col_str = str(col).strip().lower()
                if "sl" in col_str or "no" == col_str:
                    col_map[col] = "sl_no"
                elif "company" in col_str or "party" in col_str:
                    col_map[col] = "client_name"
                elif "po no" in col_str:
                    col_map[col] = "po_number"
                elif "centre" in col_str or "center" in col_str:
                    col_map[col] = "centre"
                elif "invoice no" in col_str:
                    col_map[col] = "invoice_no"
                elif col_str == "date":
                    col_map[col] = "invoice_date"
                elif "amount" in col_str and "tax" in col_str:
                    col_map[col] = "invoice_amount"
                elif "type" in col_str and "service" in col_str:
                    col_map[col] = "product"
                elif "job" in col_str and "executed" in col_str:
                    col_map[col] = "assigned_to"
                elif "no. of days" in col_str or "days" in col_str:
                    col_map[col] = "job_days"
                elif "payment" in col_str and "status" in col_str:
                    col_map[col] = "payment_status"
                elif col_str == "from":
                    col_map[col] = "job_from"
                elif col_str == "to":
                    col_map[col] = "job_to"
                elif "expense" in col_str:
                    col_map[col] = "expenses"

            df = df.rename(columns=col_map)
            df["month"]    = month
            df["year"]     = year_tag
            df["source_file"] = fname

            if "client_name" in df.columns:
                df = df[df["client_name"].notna()]
                df = df[~df["client_name"].astype(str).str.contains(
                    "total|billing|details|sl\\.no|company", case=False, na=False
                )]

            if not df.empty:
                all_data.append(df)
                print(f"  [{year_tag}] {month}: {len(df)} records")

        except Exception as e:
            print(f"  [{year_tag}] {month}: Error — {e}")

    return pd.concat(all_data, ignore_index=True) if all_data else pd.DataFrame()


def load_billing_data() -> pd.DataFrame:
    """Load all billing files and combine"""
    files    = _get_all_billing_files()
    all_data = []

    for f in files:
        df = _parse_billing_file(f)
        if not df.empty:
            all_data.append(df)

    if not all_data:
        print("No billing data found!")
        return pd.DataFrame()

    combined = pd.concat(all_data, ignore_index=True)

    # Payment status normalize
    if "payment_status" in combined.columns:
        combined["payment_status"] = combined["payment_status"].astype(str).str.strip()
        combined["payment_status"] = combined["payment_status"].map(
            lambda x: "paid"    if x.lower() in ["received","paid","yes","r"]
                 else "pending"  if x.lower() in ["pending","unpaid","no","p"]
                 else "partial"  if x.lower() in ["partial","part"]
                 else "pending"
        )

    # Invoice amount numeric
    if "invoice_amount" in combined.columns:
        combined["invoice_amount"] = pd.to_numeric(
            combined["invoice_amount"].astype(str).str.replace(",","").str.replace("₹","").str.strip(),
            errors="coerce"
        ).fillna(0)

    # Payment received + outstanding
    if "invoice_amount" in combined.columns:
        combined["payment_received"] = combined.apply(
            lambda r: r["invoice_amount"] if r.get("payment_status") == "paid" else 0, axis=1
        )
        combined["outstanding_amount"] = combined.apply(
            lambda r: 0 if r.get("payment_status") == "paid" else r["invoice_amount"], axis=1
        )

    combined["od_limit"]     = 2500000
    combined["od_used"]      = combined["outstanding_amount"].cumsum().clip(upper=2500000)
    combined["contribution"] = combined["payment_received"] * 0.25

    print(f"\nTotal records: {len(combined)}")
    print(f"Years found: {combined['year'].unique().tolist() if 'year' in combined.columns else 'N/A'}")
    print(f"Total billing: Rs {combined['invoice_amount'].sum():,.0f}")
    print(f"Received: Rs {combined['payment_received'].sum():,.0f}")
    print(f"Outstanding: Rs {combined['outstanding_amount'].sum():,.0f}")

    return combined


def load_billing_by_year(year: str = None) -> pd.DataFrame:
    """Load billing for specific year"""
    df = load_billing_data()
    if df.empty or not year:
        return df
    if "year" in df.columns:
        return df[df["year"] == year]
    return df


def get_available_billing_years() -> list:
    """Get all available billing years"""
    files = _get_all_billing_files()
    years = []
    for f in files:
        fname = os.path.basename(f)
        if "2022-23" in fname: years.append("2022-23")
        elif "2023-24" in fname: years.append("2023-24")
        elif "2024-25" in fname: years.append("2024-25")
        elif "2025-26" in fname: years.append("2025-26")
        elif fname == "billing_data.xlsx": years.append("2023-24")
    return sorted(list(set(years)))


def get_accounts_summary(df: pd.DataFrame) -> dict:
    if df.empty:
        return {
            "total_outstanding": 0, "od_utilization": "0%",
            "od_available": 0, "overdue_clients": 0
        }
    total_inv = df["invoice_amount"].sum()    if "invoice_amount"    in df.columns else 0
    total_rec = df["payment_received"].sum()  if "payment_received"   in df.columns else 0
    total_out = df["outstanding_amount"].sum()if "outstanding_amount" in df.columns else 0
    od_used   = df["od_used"].max()           if "od_used"           in df.columns else 0
    od_limit  = df["od_limit"].iloc[0]        if "od_limit"          in df.columns else 2500000
    od_pct    = od_used / od_limit * 100 if od_limit > 0 else 0
    overdue   = len(df[df["payment_status"] == "pending"]) if "payment_status" in df.columns else 0

    return {
        "total_invoiced":    total_inv,
        "total_collected":   total_rec,
        "total_outstanding": total_out,
        "od_utilization":    f"{od_pct:.1f}%",
        "od_available":      od_limit - od_used,
        "overdue_clients":   overdue,
    }


if __name__ == "__main__":
    print("Loading all billing data...")
    df = load_billing_data()
    if not df.empty:
        print("\nYears available:", df["year"].unique().tolist() if "year" in df.columns else "N/A")
        print("Sample:")
        print(df.head(3).to_string())