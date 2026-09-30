"""
Permaweld Intelligent Stock Tracking System
- Auto reduce stock from Billing & Dispatch
- Theoretical vs Physical stock
- Mismatch alerts
- Quarterly verification
- Reports
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta

STOCK_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_data.xlsx"


# ════════════════════════════════════════════════════════════
# 1. LOAD OPENING STOCK (from Stock sheet)
# ════════════════════════════════════════════════════════════
def load_opening_stock() -> pd.DataFrame:
    """
    Parse Stock sheet — multi-column format
    Returns: DataFrame with columns: product, pack, grade, opening_qty, category
    """
    try:
        df = pd.read_excel(STOCK_FILE, sheet_name="Stock", header=None)

        records = []
        current_category = ""

        # Column groups: (product, pack, grade, qty, dispatch, bal_qty)
        col_groups = [
            (0, 1, 2, 3, 4, 5),    # OMEGA group
            (6, 7, 8, 9, 10, 11),   # CTRL/NANO/MAGNA group
            (12, 13, 14, 15, 16, None),  # TLV group
        ]

        # Find header row (row 1)
        # Find category rows (row 2 onwards where pack/grade are NaN)
        for row_idx in range(2, len(df)):
            row = df.iloc[row_idx]

            for grp in col_groups:
                prod_col = grp[0]
                pack_col = grp[1]
                grade_col= grp[2]
                qty_col  = grp[3]
                bal_col  = grp[5]

                prod_val = row.iloc[prod_col] if prod_col < len(row) else None
                pack_val = row.iloc[pack_col] if pack_col < len(row) else None
                qty_val  = row.iloc[qty_col]  if qty_col  < len(row) else None
                bal_val  = row.iloc[bal_col]  if bal_col  is not None and bal_col < len(row) else None

                if pd.isna(prod_val) or str(prod_val).strip() == "":
                    continue

                prod_str = str(prod_val).strip()

                # Check if category header
                if pd.isna(pack_val) and pd.isna(qty_val):
                    # This is a category row
                    current_category = prod_str
                    continue

                # Data row
                try:
                    qty   = float(qty_val)  if pd.notna(qty_val)  else 0
                    bal   = float(bal_val)  if pd.notna(bal_val)  else qty
                    pack  = str(pack_val).strip()  if pd.notna(pack_val)  else ""
                    grade = str(grade_col).strip() if pd.notna(grade_col) else ""
                except:
                    continue

                records.append({
                    "product":      prod_str,
                    "pack":         pack,
                    "opening_qty":  qty,
                    "balance":      bal,
                    "category":     current_category,
                })

        df_out = pd.DataFrame(records)
        df_out = df_out[df_out["product"].notna()]
        df_out = df_out[~df_out["product"].str.lower().str.contains("product|grease|nan", na=False)]
        return df_out

    except Exception as e:
        print(f"Opening stock load error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# 2. LOAD DISPATCH/SALES (from Billing & Dispatch sheet)
# ════════════════════════════════════════════════════════════
def load_dispatch_data() -> pd.DataFrame:
    """Load Billing & Dispatch sheet"""
    try:
        df = pd.read_excel(STOCK_FILE, sheet_name="Billing & Dispatch 26-2027")

        # Clean columns
        df.columns = [str(c).strip() for c in df.columns]

        # Rename
        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if "inv" in cl and "date" in cl:  rename[c] = "inv_date"
            elif "inv" in cl and "no" in cl:  rename[c] = "inv_no"
            elif "customer" in cl:            rename[c] = "client_name"
            elif "place" in cl:               rename[c] = "place"
            elif "product" in cl:             rename[c] = "product"
            elif "qty" in cl:                 rename[c] = "qty_str"
            elif "courier" in cl:             rename[c] = "courier"
            elif "dkt" in cl and "no" in cl:  rename[c] = "dkt_no"
            elif "delivery" in cl and "dt" in cl: rename[c] = "delivery_date"
            elif "remarks" in cl:             rename[c] = "remarks"
            elif "sl" in cl or "sl." in cl:   rename[c] = "sl_no"
        df.rename(columns=rename, inplace=True)

        # Remove header/category rows
        if "sl_no" in df.columns:
            df = df[pd.to_numeric(df["sl_no"], errors="coerce").notna()]

        # Parse qty — "20 Kgs", "05 Kgs", "02 Nos" → numeric
        if "qty_str" in df.columns:
            df["qty"] = df["qty_str"].astype(str).str.extract(r'(\d+\.?\d*)')[0]
            df["qty"] = pd.to_numeric(df["qty"], errors="coerce").fillna(0)
            df["unit"]= df["qty_str"].astype(str).str.extract(r'(\D+)$')[0].str.strip()
        else:
            df["qty"] = 0

        # Parse date
        if "inv_date" in df.columns:
            df["inv_date"] = pd.to_datetime(df["inv_date"], errors="coerce", dayfirst=True)

        # Clean product
        if "product" in df.columns:
            df["product"] = df["product"].astype(str).str.strip()
            df = df[df["product"].notna()]
            df = df[~df["product"].str.lower().isin(["nan","none",""])]

        df.reset_index(drop=True, inplace=True)
        return df

    except Exception as e:
        print(f"Dispatch load error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# 3. MATCH PRODUCTS (Sales → Stock)
# ════════════════════════════════════════════════════════════
def match_product(dispatch_product: str, stock_products: list) -> str:
    """
    Fuzzy match dispatch product name to stock product name
    e.g. "Omega 95" → "95" (stock product number)
    """
    if not dispatch_product or dispatch_product.lower() in ["nan","none",""]:
        return None

    dp = dispatch_product.lower().strip()

    # Direct match
    for sp in stock_products:
        if str(sp).lower().strip() == dp:
            return sp

    # Partial match — extract number/code
    import re
    # Extract numbers from dispatch product
    nums = re.findall(r'\d+', dp)

    for sp in stock_products:
        sp_str = str(sp).lower().strip()
        sp_nums = re.findall(r'\d+', sp_str)

        # If any number matches
        if nums and sp_nums:
            if any(n in sp_nums for n in nums):
                return sp

        # Word match
        dp_words = set(dp.split())
        sp_words = set(sp_str.split())
        if dp_words & sp_words:  # intersection
            return sp

    return None


# ════════════════════════════════════════════════════════════
# 4. CALCULATE THEORETICAL STOCK
# ════════════════════════════════════════════════════════════
def calculate_theoretical_stock() -> pd.DataFrame:
    """
    Formula: Theoretical = Opening Stock - Total Dispatched
    Returns comparison DataFrame
    """
    opening = load_opening_stock()
    dispatch = load_dispatch_data()

    if opening.empty:
        return pd.DataFrame()

    stock_products = opening["product"].tolist()

    # Calculate total dispatched per product
    if not dispatch.empty and "product" in dispatch.columns and "qty" in dispatch.columns:
        # Match dispatch products to stock products
        dispatch["matched_product"] = dispatch["product"].apply(
            lambda x: match_product(x, stock_products)
        )

        # Group by matched product
        dispatched_qty = dispatch.groupby("matched_product")["qty"].sum().reset_index()
        dispatched_qty.columns = ["product", "total_dispatched"]

        # Merge with opening stock
        result = opening.merge(dispatched_qty, on="product", how="left")
        result["total_dispatched"] = result["total_dispatched"].fillna(0)
    else:
        result = opening.copy()
        result["total_dispatched"] = 0

    # Calculate theoretical
    result["theoretical_stock"] = result["opening_qty"] - result["total_dispatched"]
    result["physical_stock"]    = result["balance"]  # Current balance in stock file
    result["difference"]        = result["physical_stock"] - result["theoretical_stock"]
    result["match_status"]      = result["difference"].apply(
        lambda x: "✅ Match" if abs(x) < 0.1 else ("⚠️ Low" if x < 0 else "❌ Mismatch")
    )

    return result


# ════════════════════════════════════════════════════════════
# 5. GET MISMATCHES
# ════════════════════════════════════════════════════════════
def get_mismatches() -> pd.DataFrame:
    """Get products where physical != theoretical"""
    df = calculate_theoretical_stock()
    if df.empty:
        return pd.DataFrame()
    return df[df["difference"].abs() > 0.1].sort_values("difference")


# ════════════════════════════════════════════════════════════
# 6. QUARTERLY VERIFICATION
# ════════════════════════════════════════════════════════════
QUARTERLY_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\quarterly_verification.xlsx"

def get_quarterly_status() -> dict:
    """Check if quarterly verification is due"""
    try:
        if os.path.exists(QUARTERLY_FILE):
            df = pd.read_excel(QUARTERLY_FILE)
            if not df.empty and "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"], errors="coerce")
                last_verify = df["date"].max()
                days_since  = (datetime.now() - last_verify).days
                next_due    = last_verify + timedelta(days=90)
                days_left   = (next_due - datetime.now()).days
                return {
                    "last_verification": last_verify.strftime("%d-%b-%Y"),
                    "days_since":        days_since,
                    "next_due":          next_due.strftime("%d-%b-%Y"),
                    "days_left":         days_left,
                    "is_due":            days_left <= 0,
                    "due_soon":          days_left <= 15,
                }
    except: pass

    return {
        "last_verification": "Never",
        "days_since":        999,
        "next_due":          "Overdue",
        "days_left":         0,
        "is_due":            True,
        "due_soon":          True,
    }


def save_quarterly_verification(verified_by: str, notes: str = ""):
    """Save quarterly verification record"""
    import openpyxl

    data = {
        "date":        [str(datetime.now().strftime("%Y-%m-%d %H:%M"))],
        "verified_by": [verified_by],
        "notes":       [notes],
        "products_checked": [len(load_opening_stock())],
    }
    df_new = pd.DataFrame(data)

    if os.path.exists(QUARTERLY_FILE):
        df_old = pd.read_excel(QUARTERLY_FILE)
        df_out = pd.concat([df_old, df_new], ignore_index=True)
    else:
        df_out = df_new

    os.makedirs(os.path.dirname(QUARTERLY_FILE), exist_ok=True)
    df_out.to_excel(QUARTERLY_FILE, index=False)


# ════════════════════════════════════════════════════════════
# 7. STOCK DIFFERENCE REPORT
# ════════════════════════════════════════════════════════════
def generate_difference_report() -> pd.DataFrame:
    """Generate hidden stock difference report"""
    df = calculate_theoretical_stock()
    if df.empty:
        return pd.DataFrame()

    # Add extra analysis
    dispatch = load_dispatch_data()
    total_dispatched_value = 0
    if not dispatch.empty and "qty" in dispatch.columns:
        total_dispatched_value = dispatch["qty"].sum()

    report = df[[
        "product","category","opening_qty",
        "total_dispatched","theoretical_stock",
        "physical_stock","difference","match_status"
    ]].copy()

    report["abs_difference"] = report["difference"].abs()
    report = report.sort_values("abs_difference", ascending=False)

    return report


# ════════════════════════════════════════════════════════════
# 8. DISPATCH HISTORY PER PRODUCT
# ════════════════════════════════════════════════════════════
def get_product_dispatch_history(product_name: str) -> pd.DataFrame:
    """Get all dispatch records for a specific product"""
    dispatch = load_dispatch_data()
    if dispatch.empty or "product" not in dispatch.columns:
        return pd.DataFrame()

    opening     = load_opening_stock()
    stock_prods = opening["product"].tolist()
    matched     = match_product(product_name, stock_prods)

    if not matched:
        # Direct search
        return dispatch[dispatch["product"].str.contains(
            product_name, case=False, na=False
        )]

    return dispatch[dispatch["matched_product"] == matched] if "matched_product" in dispatch.columns else \
           dispatch[dispatch["product"].str.contains(product_name, case=False, na=False)]


if __name__ == "__main__":
    print("Testing Intelligent Stock System...")
    print("\n=== Opening Stock ===")
    op = load_opening_stock()
    print(f"Products: {len(op)}")
    print(op.head())

    print("\n=== Dispatch Data ===")
    dp = load_dispatch_data()
    print(f"Dispatch records: {len(dp)}")
    print(dp.head())

    print("\n=== Theoretical Stock ===")
    th = calculate_theoretical_stock()
    print(th[["product","opening_qty","total_dispatched","theoretical_stock","physical_stock","difference","match_status"]].head(10))

    print("\n=== Mismatches ===")
    mm = get_mismatches()
    print(f"Mismatches: {len(mm)}")