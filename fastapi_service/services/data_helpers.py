import os

import pandas as pd

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai


def append_row_creating_file(file_path: str, sheet_name: str, columns: list, row: dict):
    """Same pattern as login_dashboard.py's _save_stock_entry/_save_tender_submission/
    _save_outstanding_update: create the workbook+sheet with a fixed header if the
    file doesn't exist yet, else append a row to the existing sheet."""
    import openpyxl

    if os.path.exists(file_path):
        wb = openpyxl.load_workbook(file_path)
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            ws.append(columns)
        else:
            ws = wb[sheet_name]
    else:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.append(columns)

    ws.append([row.get(col, "") for col in columns])
    wb.save(file_path)


def dedup_df(df):
    if df is None or df.empty:
        return df
    return df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)


def load_billing_df() -> pd.DataFrame:
    try:
        from agents.accounts_agent import _load_billing
        df = _load_billing()
        if df is not None and not df.empty:
            return df
    except Exception:
        pass
    return pd.DataFrame()
