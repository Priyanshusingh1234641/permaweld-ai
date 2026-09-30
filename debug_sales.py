import pandas as pd

SALES_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"

xl = pd.ExcelFile(SALES_FILE)
print("Sheets:", xl.sheet_names)

for sheet in xl.sheet_names:
    print(f"\n=== {sheet} ===")
    raw = pd.read_excel(SALES_FILE, sheet_name=sheet, header=None, nrows=7)
    for i, row in raw.iterrows():
        vals = [str(v)[:25] for v in row.values if str(v).strip() not in ["nan","None",""]]
        if vals:
            print(f"  Row {i}: {vals}")

    # Also check Gross Total column
    print("\n  --- Revenue Check ---")
    for hr in range(0, 6):
        try:
            df = pd.read_excel(SALES_FILE, sheet_name=sheet, header=hr)
            df.columns = [str(c).strip() for c in df.columns]
            gt_cols = [c for c in df.columns if "gross" in c.lower() or "total" in c.lower()]
            vch_cols = [c for c in df.columns if "voucher" in c.lower()]
            if gt_cols and vch_cols:
                vch_col = vch_cols[0]
                gt_col  = gt_cols[0]
                valid   = df[df[vch_col].notna() & (df[vch_col].astype(str).str.strip() != "")]
                revenue = pd.to_numeric(valid[gt_col], errors="coerce").sum()
                print(f"  Header row {hr}: {len(valid)} transactions | Revenue: Rs {revenue:,.0f}")
                break
        except:
            pass