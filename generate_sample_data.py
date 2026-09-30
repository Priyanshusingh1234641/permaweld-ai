import pandas as pd
import os
 
# Folders
os.makedirs("data/desk1_sales", exist_ok=True)
os.makedirs("data/desk2_tender", exist_ok=True)
os.makedirs("data/desk3_accounts", exist_ok=True)
 
# ── DESK 1 - Sales & Operations ──────────────────────────────
desk1 = pd.DataFrame({
    "tender_id":      ["T001","T002","T003","T004","T005"],
    "client_name":    ["ABC Steel","XYZ Refinery","PQR Cement","LMN Power","DEF Auto"],
    "offer_date":     ["2024-01-10","2024-01-15","2024-02-01","2024-02-10","2024-03-01"],
    "tender_date":    ["2024-01-20","2024-01-25","2024-02-10","2024-02-20","2024-03-10"],
    "status":         ["won","lost","won","pending","won"],
    "order_value":    [450000, 320000, 580000, 210000, 670000],
    "product":        ["TLV Steam Trap","CTRL Leak Kit","TLV Air Valve","Omega Lubricant","CTRL Repair Kit"],
    "stock_status":   ["in_stock","out_of_stock","in_stock","in_stock","transit"],
    "transit_status": ["delivered","N/A","in_transit","pending","dispatched"],
    "order_complete": ["Yes","No","No","No","Yes"],
})
desk1.to_excel("data/desk1_sales/sales_data.xlsx", index=False)
print("Desk 1 Excel created")
 
# ── DESK 2 - Tender Management ────────────────────────────────
desk2 = pd.DataFrame({
    "tender_id":          ["T001","T002","T003","T004","T005"],
    "client_name":        ["ABC Steel","XYZ Refinery","PQR Cement","LMN Power","DEF Auto"],
    "tender_value":       [450000, 320000, 580000, 210000, 670000],
    "estimated_cost":     [300000, 220000, 400000, 150000, 450000],
    "actual_cost":        [310000, 230000, 390000, 0, 440000],
    "allocated_manpower": [5, 4, 6, 3, 7],
    "actual_manpower":    [6, 4, 5, 0, 7],
    "po_received":        [True, False, True, False, True],
    "submitted_on_time":  [True, True, False, True, True],
    "deadline":           ["2024-01-20","2024-01-25","2024-02-10","2024-02-20","2024-03-10"],
    "current_year_po":    ["Yes","No","Yes","No","Yes"],
})
desk2.to_excel("data/desk2_tender/tender_data.xlsx", index=False)
print("Desk 2 Excel created")
 
# ── DESK 3 - Accounts ─────────────────────────────────────────
desk3 = pd.DataFrame({
    "client_name":        ["ABC Steel","XYZ Refinery","PQR Cement","LMN Power","DEF Auto"],
    "invoice_amount":     [450000, 320000, 580000, 210000, 670000],
    "payment_received":   [450000, 0, 290000, 0, 670000],
    "outstanding_amount": [0, 320000, 290000, 210000, 0],
    "payment_date":       ["2024-02-15","","2024-03-01","","2024-03-20"],
    "payment_days":       [26, 0, 19, 0, 19],
    "od_limit":           [500000, 500000, 500000, 500000, 500000],
    "od_used":            [0, 320000, 290000, 210000, 0],
    "receipt_no":         ["REC001","","REC002","","REC003"],
    "contribution":       [140000, 90000, 180000, 60000, 220000],
    "payment_status":     ["paid","overdue","partial","overdue","paid"],
})
desk3.to_excel("data/desk3_accounts/accounts_data.xlsx", index=False)
print("Desk 3 Excel created")
 
print("\nSample data ready! Now run main.py.")