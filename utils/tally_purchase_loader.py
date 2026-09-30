"""
Permaweld Tally Purchase Register Loader
Reads tally_purchases.xlsx from data/tally_exports/

Export from Tally: Gateway → Display → Account Books → Purchase Register → Excel
"""
import os
import pandas as pd

TALLY_DIR    = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_exports"
PURCHASE_FILE = os.path.join(TALLY_DIR, "tally_purchases.xlsx")


def load_tally_purchases() -> pd.DataFrame:
    """Load Tally Purchase Register Excel export"""
    if not os.path.exists(PURCHASE_FILE):
        return pd.DataFrame()

    try:
        raw = pd.read_excel(PURCHASE_FILE, header=None)

        # Find header row — has "Date" + "Particulars"
        header_row = 3
        for i, row in raw.iterrows():
            vals = [str(v).strip().lower() for v in row.values if pd.notna(v)]
            if "date" in vals and "particulars" in vals:
                header_row = i
                break

        df = pd.read_excel(PURCHASE_FILE, header=header_row)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)

        # Column rename
        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if cl == "date":                              rename[c] = "date"
            elif cl == "particulars":                     rename[c] = "vendor"
            elif "vch no" in cl or "voucher no" in cl:   rename[c] = "voucher_no"
            elif cl in ("vch type", "voucher type"):      rename[c] = "vch_type"
            elif cl == "debit":                           rename[c] = "debit"
            elif cl == "credit":                          rename[c] = "credit"
            elif "amount" in cl or "value" in cl or "net total" in cl:
                if "amount" not in rename.values():
                    rename[c] = "amount"
        df.rename(columns=rename, inplace=True)

        # Date filter
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df[df["date"].notna()]

        # Voucher type filter
        if "vch_type" in df.columns:
            df = df[df["vch_type"].astype(str).str.upper().str.contains("PURCHASE", na=False)]

        # Clean vendors
        if "vendor" in df.columns:
            df = df[df["vendor"].notna()]
            df = df[~df["vendor"].astype(str).str.lower().str.contains(
                r"total|grand|nan|particulars|^$", na=False, regex=True)]
            df = df[df["vendor"].astype(str).str.strip() != ""]

        # Amount column
        if "amount" not in df.columns:
            if "credit" in df.columns:
                df["amount"] = pd.to_numeric(df["credit"], errors="coerce").fillna(0)
            elif "debit" in df.columns:
                df["amount"] = pd.to_numeric(df["debit"], errors="coerce").fillna(0)
            else:
                df["amount"] = 0
        else:
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0)

        df = df[df["amount"] > 0]
        df.reset_index(drop=True, inplace=True)

        total = df["amount"].sum()
        vendors = df["vendor"].nunique() if "vendor" in df.columns else 0
        print(f"✅ Tally Purchases: {len(df)} bills | {vendors} vendors | Rs {total:,.0f}")
        return df

    except Exception as e:
        print(f"Purchase load error: {e}")
        return pd.DataFrame()


def get_purchase_summary() -> dict:
    df = load_tally_purchases()
    if df.empty:
        return {"total_purchases": 0, "total_bills": 0, "unique_vendors": 0,
                "top_vendors": [], "monthly": {}}

    total   = df["amount"].sum() if "amount" in df.columns else 0
    vendors = df["vendor"].nunique() if "vendor" in df.columns else 0

    top_vendors = []
    if "vendor" in df.columns and "amount" in df.columns:
        top = df.groupby("vendor")["amount"].sum().nlargest(10)
        top_vendors = [{"vendor": k, "amount": v} for k, v in top.items()]

    monthly = {}
    if "date" in df.columns and "amount" in df.columns:
        df2 = df.copy()
        df2["month"] = df2["date"].dt.strftime("%b-%Y")
        monthly = df2.groupby("month")["amount"].sum().to_dict()

    return {
        "total_purchases": total,
        "total_bills":     len(df),
        "unique_vendors":  vendors,
        "top_vendors":     top_vendors,
        "monthly":         monthly,
    }


def check_purchase_file() -> bool:
    return os.path.exists(PURCHASE_FILE)
