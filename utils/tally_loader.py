"""
Permaweld Tally Data Loader
Reads Tally exported Excel files:
- tally_sales.xlsx     (Sales/Proforma Invoice Register)
- tally_stock.xlsx     (Stock Summary)
- tally_outstanding.xlsx (Bills Receivable)
"""
import pandas as pd
import os

TALLY_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_exports"

SALES_FILE       = os.path.join(TALLY_DIR, "tally_sales.xlsx")
STOCK_FILE       = os.path.join(TALLY_DIR, "tally_stock.xlsx")
OUTSTANDING_FILE = os.path.join(TALLY_DIR, "tally_outstanding.xlsx")


# ════════════════════════════════════════════════════════════
# SALES LOADER
# ════════════════════════════════════════════════════════════
def load_tally_sales() -> pd.DataFrame:
    """Load Tally Sales Register"""
    if not os.path.exists(SALES_FILE):
        print(f"Tally sales file not found: {SALES_FILE}")
        return pd.DataFrame()

    try:
        raw = pd.read_excel(SALES_FILE, header=None)

        # Find header row — has "Date", "Particulars"
        header_row = 3
        for i, row in raw.iterrows():
            vals = [str(v).strip().lower() for v in row.values if pd.notna(v)]
            if "date" in vals and "particulars" in vals:
                header_row = i
                break

        df = pd.read_excel(SALES_FILE, header=header_row)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)

        # Rename columns
        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if cl == "date":                rename[c] = "date"
            elif cl == "particulars":       rename[c] = "client_name"
            elif cl == "vch type":          rename[c] = "vch_type"
            elif "vch no" in cl:            rename[c] = "voucher_no"
            elif cl == "debit":             rename[c] = "debit"
            elif cl == "credit":            rename[c] = "credit"
            elif cl in ("value", "amount", "net total"): rename[c] = "value"
        df.rename(columns=rename, inplace=True)

        # Filter valid rows — date must be present
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df[df["date"].notna()]

        # Filter only SALES vouchers
        if "vch_type" in df.columns:
            df = df[df["vch_type"].astype(str).str.upper().str.contains("SALES", na=False)]

        # Clean client names
        if "client_name" in df.columns:
            df = df[df["client_name"].notna()]
            df = df[~df["client_name"].astype(str).str.lower().str.contains(
                "total|grand|nan|particulars", na=False
            )]

        # Amount columns
        for col in ["debit","credit","value"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        # Gross total — prefer an explicit Value/Amount column, else Debit/Credit
        if "value" in df.columns:
            df["gross_total"] = df["value"]
        elif "debit" in df.columns:
            df["gross_total"] = df["debit"]
        elif "credit" in df.columns:
            df["gross_total"] = df["credit"]
        else:
            df["gross_total"] = 0

        df.reset_index(drop=True, inplace=True)
        print(f"Tally Sales: {len(df)} records | Revenue: Rs {df['gross_total'].sum():,.0f}")
        return df

    except Exception as e:
        print(f"Tally sales error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# STOCK LOADER
# ════════════════════════════════════════════════════════════
def load_tally_stock() -> pd.DataFrame:
    """Load Tally Stock Summary"""
    if not os.path.exists(STOCK_FILE):
        print(f"Tally stock file not found: {STOCK_FILE}")
        return pd.DataFrame()

    try:
        raw = pd.read_excel(STOCK_FILE, header=None)

        records  = []
        category = ""

        for i, row in raw.iterrows():
            # Skip first 6 rows (headers)
            if i < 6: continue

            col_a = str(row.iloc[0]).strip() if pd.notna(row.iloc[0]) else ""
            col_b = row.iloc[1] if len(row) > 1 else None
            col_c = row.iloc[2] if len(row) > 2 else None
            col_d = row.iloc[3] if len(row) > 3 else None

            if not col_a: continue

            # Category row — no quantity/value
            b_empty = pd.isna(col_b) or str(col_b).strip() == ""
            c_empty = pd.isna(col_c) or str(col_c).strip() == ""

            if b_empty and c_empty:
                # Check if it looks like category (all caps or title case, no numbers)
                if not any(c.isdigit() for c in col_a[:10]):
                    category = col_a
                continue

            # Product row
            try:
                qty   = float(col_b) if pd.notna(col_b) else 0
                rate  = float(col_c) if pd.notna(col_c) else 0
                value = float(col_d) if pd.notna(col_d) else 0
            except:
                continue

            records.append({
                "product":         col_a,
                "category":        category,
                "quantity":        qty,
                "rate":            rate,
                "value":           value,
                "closing_balance": qty,
            })

        df = pd.DataFrame(records)
        if df.empty:
            return pd.DataFrame()

        # Filter valid products
        df = df[df["product"].notna()]
        df = df[~df["product"].str.lower().str.contains(
            "total|grand|particulars|stock summary|closing|^nan$", na=False
        )]
        df = df[df["product"].str.strip() != ""]
        df.reset_index(drop=True, inplace=True)

        print(f"✅ Tally Stock: {len(df)} products, {df['category'].nunique()} categories")
        return df

    except Exception as e:
        print(f"Tally stock error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# OUTSTANDING LOADER
# ════════════════════════════════════════════════════════════
def load_tally_outstanding() -> pd.DataFrame:
    """Load Tally Bills Receivable / Outstanding"""
    if not os.path.exists(OUTSTANDING_FILE):
        print(f"Tally outstanding file not found: {OUTSTANDING_FILE}")
        return pd.DataFrame()

    try:
        raw = pd.read_excel(OUTSTANDING_FILE, header=None)

        # Find header row — has "Date", "Party's Name", "Pending"
        header_row = 3
        for i, row in raw.iterrows():
            vals = [str(v).strip().lower() for v in row.values if pd.notna(v)]
            if "date" in vals and any("party" in v or "pending" in v for v in vals):
                header_row = i
                break

        df = pd.read_excel(OUTSTANDING_FILE, header=header_row)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)

        # Rename columns
        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if cl == "date":                    rename[c] = "bill_date"
            elif "ref" in cl:                   rename[c] = "ref_no"
            elif "party" in cl:                 rename[c] = "client_name"
            elif "pending" in cl:               rename[c] = "pending_amount"
            elif "due" in cl and "on" in cl:    rename[c] = "due_date"
            elif "overdue" in cl:               rename[c] = "overdue_days"
        df.rename(columns=rename, inplace=True)

        # Filter valid rows
        if "client_name" in df.columns:
            df = df[df["client_name"].notna()]
            df = df[~df["client_name"].astype(str).str.lower().str.contains(
                "total|grand|nan|party|pending bills", na=False
            )]
            df = df[df["client_name"].astype(str).str.strip() != ""]

        # Date columns
        for col in ["bill_date","due_date"]:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")

        # Numeric columns
        for col in ["pending_amount","overdue_days"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        df.reset_index(drop=True, inplace=True)

        total_outstanding = df["pending_amount"].sum() if "pending_amount" in df.columns else 0
        print(f"✅ Tally Outstanding: {len(df)} bills | Total: Rs {total_outstanding:,.0f}")
        return df

    except Exception as e:
        print(f"Tally outstanding error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# SUMMARY FUNCTIONS
# ════════════════════════════════════════════════════════════
def get_tally_sales_summary() -> dict:
    df = load_tally_sales()
    if df.empty:
        return {"total_revenue":0,"total_clients":0,"total_transactions":0}
    return {
        "total_revenue":      df["gross_total"].sum() if "gross_total" in df.columns else 0,
        "total_clients":      df["client_name"].nunique() if "client_name" in df.columns else 0,
        "total_transactions": len(df),
    }


def get_tally_stock_summary() -> dict:
    df = load_tally_stock()
    if df.empty:
        return {"total_products":0,"oos_count":0,"low_stock_count":0}

    bal_col = "closing_balance" if "closing_balance" in df.columns else "quantity"
    oos  = df[df[bal_col] <= 0] if bal_col in df.columns else pd.DataFrame()
    low  = df[(df[bal_col] > 0) & (df[bal_col] <= 5)] if bal_col in df.columns else pd.DataFrame()

    return {
        "total_products":  len(df),
        "oos_count":       len(oos),
        "low_stock_count": len(low),
        "oos_products":    oos["product"].tolist() if not oos.empty and "product" in oos.columns else [],
        "low_products":    low["product"].tolist() if not low.empty and "product" in low.columns else [],
    }


def get_tally_outstanding_summary() -> dict:
    df = load_tally_outstanding()
    if df.empty:
        return {"total_outstanding":0,"total_bills":0,"overdue_count":0}

    total_out  = df["pending_amount"].sum() if "pending_amount" in df.columns else 0
    overdue    = df[df["overdue_days"] > 0] if "overdue_days" in df.columns else pd.DataFrame()
    critical   = df[df["overdue_days"] > 45] if "overdue_days" in df.columns else pd.DataFrame()

    return {
        "total_outstanding": total_out,
        "total_bills":       len(df),
        "overdue_count":     len(overdue),
        "critical_count":    len(critical),
        "top_outstanding":   df.nlargest(5,"pending_amount")[["client_name","pending_amount","overdue_days"]].to_dict("records") if "pending_amount" in df.columns else [],
    }


def check_tally_files() -> dict:
    """Check which tally files are available"""
    return {
        "sales":       os.path.exists(SALES_FILE),
        "stock":       os.path.exists(STOCK_FILE),
        "outstanding": os.path.exists(OUTSTANDING_FILE),
    }


if __name__ == "__main__":
    print("=== Tally Data Loader Test ===\n")

    # Check files
    files = check_tally_files()
    print("Files available:")
    for k, v in files.items():
        print(f"  {k}: {'✅' if v else '❌'}")

    print("\n--- Sales ---")
    df_s = load_tally_sales()
    if not df_s.empty:
        print(f"Records: {len(df_s)}")
        print(f"Columns: {df_s.columns.tolist()}")
        print(f"Revenue: Rs {df_s['gross_total'].sum():,.0f}")
        print(df_s.head(3).to_string())

    print("\n--- Stock ---")
    df_st = load_tally_stock()
    if not df_st.empty:
        print(f"Products: {len(df_st)}")
        print(f"Columns: {df_st.columns.tolist()}")
        print(df_st.head(3).to_string())

    print("\n--- Outstanding ---")
    df_o = load_tally_outstanding()
    if not df_o.empty:
        print(f"Bills: {len(df_o)}")
        print(f"Total: Rs {df_o['pending_amount'].sum():,.0f}")
        print(df_o.head(3).to_string())