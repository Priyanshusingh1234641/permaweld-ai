"""
Permaweld Accounts Agent — Updated
Multiple billing files support:
- billing_data.xlsx
- billing_data2024-25.xlsx
- billing_data2025-26.xlsx (future)
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
import os
import glob
from utils.ai_helper import ask_claude

BILLING_DIR  = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk3_accounts"
BILLING_FILE = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk3_accounts/billing_data.xlsx"

MONTH_SHEETS = [
    "April ", "May", "June", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"
]

MONTH_DISPLAY = {
    "April ":"April", "May":"May", "June":"June", "Jul":"July",
    "Aug":"August", "Sep":"September", "Oct":"October",
    "Nov":"November", "Dec":"December", "Jan":"January",
    "Feb":"February", "Mar":"March"
}

_billing_cache = None


def _get_all_billing_files() -> list:
    """Auto detect all billing_data*.xlsx files"""
    files = []
    if os.path.exists(BILLING_FILE):
        files.append(BILLING_FILE)
    pattern = os.path.join(BILLING_DIR, "billing_data*.xlsx")
    for f in sorted(glob.glob(pattern)):
        if f != BILLING_FILE and f not in files:
            files.append(f)
    return files


def _get_year_tag(filepath: str) -> str:
    fname = os.path.basename(filepath)
    if "2024-25" in fname: return "2024-25"
    elif "2025-26" in fname: return "2025-26"
    elif "2026-27" in fname: return "2026-27"
    elif "2022-23" in fname: return "2022-23"
    return "2023-24"


def _parse_one_billing_file(filepath: str) -> pd.DataFrame:
    """Parse one billing Excel file"""
    if not os.path.exists(filepath):
        return pd.DataFrame()

    xl       = pd.ExcelFile(filepath)
    all_data = []
    year_tag = _get_year_tag(filepath)
    fname    = os.path.basename(filepath)

    for month in MONTH_SHEETS:
        sheet = None
        for s in xl.sheet_names:
            if month.lower().strip() in s.lower().strip():
                sheet = s
                break
        if not sheet:
            continue

        try:
            # Single parse — find header row in-memory, no second read
            raw        = xl.parse(sheet, header=None)
            header_row = 0
            for i, row in raw.iterrows():
                for v in row.values:
                    if "company" in str(v).strip().lower():
                        header_row = i
                        break
                if header_row > 0:
                    break

            df = raw.iloc[header_row:].reset_index(drop=True)
            new_cols = [str(c).strip().replace("\n"," ").replace("  "," ")
                        for c in df.iloc[0].tolist()]
            df = df.iloc[1:].reset_index(drop=True)
            df.columns = new_cols
            df = df.loc[:, ~df.columns.duplicated()]   # drop duplicate cols
            df = df.dropna(how="all")

            col_map = {}
            for col in df.columns:
                c = col.strip().lower()
                if c == "company":                    col_map[col] = "client_name"
                elif c == "po no.":                   col_map[col] = "po_number"
                elif c == "centre":                   col_map[col] = "centre"
                elif c == "invoice no.":              col_map[col] = "invoice_no"
                elif c == "date":                     col_map[col] = "invoice_date"
                elif c == "amount [without tax]":     col_map[col] = "invoice_amount"
                elif c == "type of service":          col_map[col] = "product"
                elif c == "job executed by":          col_map[col] = "assigned_to"
                elif c == "no. of days":              col_map[col] = "job_days"
                elif c == "payment status":           col_map[col] = "payment_status"
                elif c == "from":                     col_map[col] = "job_from"
                elif c == "to":                       col_map[col] = "job_to"
                elif "sl" in c and "no" in c:         col_map[col] = "sl_no"

            df = df.rename(columns=col_map)
            df["month"]       = MONTH_DISPLAY.get(month, month.strip())
            df["year"]        = year_tag
            df["source_file"] = fname

            if "client_name" in df.columns:
                df = df[df["client_name"].notna()]
                df = df[~df["client_name"].astype(str).str.strip().str.contains(
                    "total|billing|details|sl\\.no|company|no\\.|^nan$|refinery",
                    case=False, na=False
                )]
                df = df[df["client_name"].astype(str).str.strip() != ""]

            if not df.empty:
                all_data.append(df)
                print(f"  [{year_tag}] {month.strip()}: {len(df)} records")

        except Exception as e:
            print(f"  [{year_tag}] {month}: Error — {e}")

    return pd.concat(all_data, ignore_index=True) if all_data else pd.DataFrame()


def _load_billing(year: str = None) -> pd.DataFrame:
    global _billing_cache
    if _billing_cache is not None and not year:
        return _billing_cache

    files    = _get_all_billing_files()
    all_data = []

    for f in files:
        df = _parse_one_billing_file(f)
        if not df.empty:
            all_data.append(df)

    if not all_data:
        print("No billing data found!")
        result = pd.DataFrame()
        if not year: _billing_cache = result
        return result

    combined = pd.concat(all_data, ignore_index=True)

    # Filter by year if specified
    if year and "year" in combined.columns:
        combined = combined[combined["year"] == year]

    # Payment status normalize
    if "payment_status" in combined.columns:
        def normalize_status(x):
            try:
                x = str(x).strip().lower()
                if x in ["received","paid","yes","r"]: return "paid"
                if x in ["partial","part"]:            return "partial"
                return "pending"
            except:
                return "pending"
        combined["payment_status"] = combined["payment_status"].apply(normalize_status)

    # Amount numeric
    if "invoice_amount" in combined.columns:
        combined["invoice_amount"] = pd.to_numeric(
            combined["invoice_amount"].astype(str).str.replace(",","").str.replace("₹","").str.replace(" ",""),
            errors="coerce"
        ).fillna(0)

    # Derived columns
    combined["payment_received"] = combined.apply(
        lambda r: r.get("invoice_amount", 0) if r.get("payment_status") == "paid" else
                  r.get("invoice_amount", 0) * 0.5 if r.get("payment_status") == "partial" else 0, axis=1
    )
    combined["outstanding_amount"] = combined["invoice_amount"] - combined["payment_received"]
    combined["od_limit"]           = 2500000
    combined["od_used"]            = min(combined["outstanding_amount"].sum(), 2500000)
    combined["contribution"]       = combined["payment_received"] * 0.25

    print(f"\nTotal billing records: {len(combined)}")
    print(f"Years: {combined['year'].unique().tolist() if 'year' in combined.columns else 'N/A'}")
    print(f"Total billed: Rs {combined['invoice_amount'].sum():,.0f}")

    if not year:
        _billing_cache = combined
    return combined


def reset_cache() -> None:
    """Phase 55 — `_billing_cache` had no invalidation path (same bug
    class the standalone `utils.outstanding_loader` module had before this
    phase). This is the billing reader `agent_core.customer_identity.
    population._billing_names()` actually calls, so without this, a
    detected real change to `billing_data.xlsx` could never be reflected
    in customer-identity population without a process restart."""
    global _billing_cache
    _billing_cache = None


def get_available_billing_years() -> list:
    """Get all available billing years"""
    files = _get_all_billing_files()
    years = [_get_year_tag(f) for f in files]
    return sorted(list(set(years)))


class AccountsAgent:
    def __init__(self, year: str = None):
        self.name = "Accounts Agent"
        self.df   = _load_billing(year=year)

    def get_summary(self) -> dict:
        df = self.df
        if df.empty:
            return {"total_outstanding":0,"od_utilization":"0%","od_available":0,"overdue_clients":0}

        total_inv = df["invoice_amount"].sum()     if "invoice_amount"    in df.columns else 0
        total_rec = df["payment_received"].sum()   if "payment_received"  in df.columns else 0
        total_out = df["outstanding_amount"].sum() if "outstanding_amount" in df.columns else 0
        od_used   = total_out
        od_limit  = 2500000
        od_pct    = min(od_used / od_limit * 100, 100)
        overdue   = len(df[df["payment_status"] == "pending"]) if "payment_status" in df.columns else 0

        return {
            "total_invoiced":    total_inv,
            "total_collected":   total_rec,
            "total_outstanding": total_out,
            "od_utilization":    f"{od_pct:.1f}%",
            "od_available":      od_limit - od_used,
            "overdue_clients":   overdue,
        }

    def get_alerts(self) -> list:
        alerts = []
        df = self.df
        if df.empty: return alerts
        od_used  = df["outstanding_amount"].sum() if "outstanding_amount" in df.columns else 0
        od_limit = 2500000
        od_pct   = od_used / od_limit * 100
        if od_pct > 80:
            alerts.append(f"DESK3 CRITICAL: OD {od_pct:.0f}% used — Rs {od_used:,.0f}")
        if "payment_status" in df.columns:
            pending = df[df["payment_status"] == "pending"]
            if not pending.empty:
                total_pending = pending["outstanding_amount"].sum()
                alerts.append(f"DESK3 ACTION: {len(pending)} invoices pending — Rs {total_pending:,.0f}")
        return alerts

    def get_dataframe(self) -> pd.DataFrame:
        return self.df

    def analyze(self, query: str = "") -> str:
        df = self.df
        if df.empty:
            return "Billing data not found. Please check billing files."

        total_inv = df["invoice_amount"].sum()     if "invoice_amount"    in df.columns else 0
        total_rec = df["payment_received"].sum()   if "payment_received"  in df.columns else 0
        total_out = df["outstanding_amount"].sum() if "outstanding_amount" in df.columns else 0
        od_pct    = min(total_out / 2500000 * 100, 100)

        top_clients = ""
        if "client_name" in df.columns and "invoice_amount" in df.columns:
            tc = df.groupby("client_name")["invoice_amount"].sum().nlargest(5)
            top_clients = tc.to_string()

        pending_clients = ""
        if "payment_status" in df.columns:
            pc = df[df["payment_status"] == "pending"]
            if not pc.empty and "client_name" in pc.columns:
                pending_clients = pc.groupby("client_name")["outstanding_amount"].sum().to_string()

        prompt = f"""You are Permaweld's Accounts Analyst.

BILLING SUMMARY:
- Total Invoiced: Rs {total_inv:,.0f}
- Total Collected: Rs {total_rec:,.0f}
- Total Outstanding: Rs {total_out:,.0f}
- OD Utilization: {od_pct:.1f}%

TOP 5 CLIENTS:
{top_clients}

PENDING PAYMENTS:
{pending_clients if pending_clients else 'None'}

QUERY: {query or 'Complete accounts analysis'}

Write in English only."""

        return ask_claude(prompt, system="You are Permaweld's expert accounts analyst.")


if __name__ == "__main__":
    print("Loading billing data...")
    df = _load_billing()
    print(f"\nYears: {df['year'].unique().tolist() if 'year' in df.columns else 'N/A'}")
    agent = AccountsAgent()
    print("Summary:", agent.get_summary())