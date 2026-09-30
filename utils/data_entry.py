"""
Permaweld Data Entry Utility
Saves new entries to 'New Entries' sheet in respective Excel files
"""
import pandas as pd
import os
from datetime import datetime
from openpyxl import load_workbook

SALES_FILE    = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk1_sales/sales_data.xlsx"
BILLING_FILE  = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk3_accounts/billing_data.xlsx"
TENDER_FILE   = "C:/Users/rajpu/Desktop/permaweld_ai/data/desk2_tender/tender_data.xlsx"
NEW_SHEET     = "New Entries"


def append_to_excel(file_path: str, sheet_name: str, data: dict) -> bool:
    """Append a row to Excel file in specified sheet"""
    try:
        if not os.path.exists(file_path):
            print(f"File not found: {file_path}")
            return False

        wb = load_workbook(file_path)

        # Create sheet if not exists
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            # Write headers
            headers = list(data.keys())
            for col, header in enumerate(headers, 1):
                ws.cell(row=1, column=col, value=header)
            next_row = 2
        else:
            ws = wb[sheet_name]
            next_row = ws.max_row + 1
            # If sheet is empty, write headers first
            if next_row == 2 and ws.cell(row=1, column=1).value is None:
                headers = list(data.keys())
                for col, header in enumerate(headers, 1):
                    ws.cell(row=1, column=col, value=header)

        # Get headers from row 1
        headers = []
        for cell in ws[1]:
            if cell.value:
                headers.append(cell.value)

        # Write data row
        for col, header in enumerate(headers, 1):
            ws.cell(row=next_row, column=col, value=data.get(header, ""))

        wb.save(file_path)
        return True

    except Exception as e:
        return False


def add_sales_entry(data: dict) -> bool:
    """Add new sales entry"""
    data["Entry Date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    return append_to_excel(SALES_FILE, NEW_SHEET, data)


def add_billing_entry(data: dict) -> bool:
    """Add new billing entry"""
    data["Entry Date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    return append_to_excel(BILLING_FILE, NEW_SHEET, data)


def add_tender_entry(data: dict) -> bool:
    """Add new tender entry"""
    data["Entry Date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    return append_to_excel(TENDER_FILE, NEW_SHEET, data)


def get_new_entries(file_path: str) -> pd.DataFrame:
    """Get all new entries from Excel file"""
    try:
        if not os.path.exists(file_path):
            return pd.DataFrame()
        xl = pd.ExcelFile(file_path)
        if NEW_SHEET not in xl.sheet_names:
            return pd.DataFrame()
        df = xl.parse(NEW_SHEET)
        return df.dropna(how="all")
    except Exception as e:
        print(f"Error reading new entries: {e}")
        return pd.DataFrame()


if __name__ == "__main__":
    # Test
    test_data = {
        "Date": "2025-05-05",
        "Client Name": "TEST CLIENT",
        "Product": "OMEGA 85",
        "Voucher No": "TEST/001",
        "Narration": "Test Entry",
        "Quantity": 1,
        "Rate": 1000,
        "Value": 1000
    }
    ok = add_sales_entry(test_data)
    print("Test save:", "Success!" if ok else "Failed!")
    df = get_new_entries(SALES_FILE)
    print("New entries:", len(df))
    print(df)