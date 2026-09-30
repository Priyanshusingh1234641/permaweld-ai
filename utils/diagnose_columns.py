"""
Permaweld — Safe Column Diagnostic (NO DATA, column names only)
Run: python utils/diagnose_columns.py
"""
import pandas as pd

SALES_FILE = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk1_sales/sales_data.xlsx"

xl = pd.ExcelFile(SALES_FILE)
print(f"\n{'='*60}")
print(f"Sheets: {xl.sheet_names}")
print(f"{'='*60}")

for sheet in xl.sheet_names:
    try:
        df = xl.parse(sheet, header=3).dropna(how="all")
        df2 = df.dropna(axis=1, how="all")
        df3 = df2.loc[:, ~df2.columns.astype(str).str.contains("^Unnamed")]

        print(f"\nSheet: '{sheet}'")
        print(f"  Raw cols     : {list(df.columns)}")
        print(f"  After dropna : {list(df2.columns)}")
        print(f"  No-Unnamed   : {list(df3.columns)}")
        print(f"  Total rows   : {len(df3)}")
    except Exception as e:
        print(f"\nSheet: '{sheet}' — ERROR: {e}")

print(f"\n{'='*60}")
print("Done! No data rows — only column names present.")
print(f"{'='*60}\n")