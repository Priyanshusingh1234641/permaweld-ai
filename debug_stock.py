import pandas as pd
import os

STOCK_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_data.xlsx"

xl = pd.ExcelFile(STOCK_FILE)
print("Sheets:", xl.sheet_names)

for sheet in xl.sheet_names:
    print(f"\n=== {sheet} ===")
    raw = xl.parse(sheet, header=None, nrows=8)
    print(raw.to_string())