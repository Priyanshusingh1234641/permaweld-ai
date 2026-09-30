import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')
from utils.stock_loader import load_stock_data

df = load_stock_data()
print(f"Total rows: {len(df)}")
print(f"Columns: {df.columns.tolist()}")
if not df.empty:
    print(f"\nFirst 3 rows:")
    print(df.head(3).to_string())