# After-Tally-restore run — 2026-12-12

Produced by `scripts/after_tally_restore.py` at 2026-12-12T17:16:08.271249+00:00.
FY `2026-27`, throttle 1.3s.

| Phase | Result |
|---|---|
| verify-app | ✅ ok |

## verify-app

| Figure | App | Tally | Match |
|---|---:|---:|:--:|
| Last voucher date <br>*max across every voucher type, both sides* | 2026-12-09 | 2026-12-09 | ✅ |
| Outstanding headline (Sundry Debtors) <br>*Tally Balance Sheet ledger balance* | 11,904,747.67 | 11,904,747.67 | ✅ |
| Outstanding bill-wise total | 12,105,264.51 | 12,105,264.51 | ✅ |
| Open bills | 96 | 96 | ✅ |
| Customers with outstanding | 55 | 55 | ✅ |
| **Every customer, app vs Tally** | 55 of 55 | 55 | ✅ |
| Total payables (Sundry Creditors) | 1,791,403.84 | 1,791,403.84 | ✅ |
| Sales FY 2026-27 <br>*analytics store v_sales_vouchers vs Tally Sales Register* | 86,349,105.02 | 86,391,585.02 | ⚠ |
| Sales Dec 2026 (to date) | 1,256,124.81 | 1,256,124.81 | ✅ |
| Stock closing value <br>*Stock Summary, all groups (sum of absolute group values)* | 16,249,586.02 | 16,249,586.02 | ✅ |
| P&L net profit <br>*app source: tally; the app reads Tally's own P&L here, so this row checks for a silent fallback* | 3,797,879.02 | 3,797,879.02 | ✅ |

Customers: 55 of 55 match.

<details><summary>Raw detail</summary>

```json
{
  "tally_last_voucher_by_type": {
    "sales": "2026-12-09",
    "purchase": "2026-11-27",
    "receipt": "2026-12-07",
    "payment": "2026-12-07",
    "journal": "2026-12-09",
    "contra": "2026-12-08",
    "sales_return": "2026-09-04",
    "purchase_return": "2026-07-17"
  },
  "app_data_as_of": "2026-12-09",
  "tally_last_voucher_date": "2026-12-09",
  "tally_balance_sheet_groups": {
    "Capital Account": 40492998.34,
    "LOAN FUNDS - LONG TERM": 0.0,
    "SHARE HOLDERS' FUNDS": 0.0,
    "Reserves & Surplus": 34488972.94,
    "CAPITAL": 4762820.0,
    "Share Premium": 1241205.4,
    "Loans (Liability)": 10985867.08,
    "Deferred Tax Liablity": 0.0,
    "Bank OD A/c": 4612681.01,
    "Secured Loans": 1873186.07,
    "Unsecured Loans": 4500000.0,
    "Current Liabilities": 8926876.69,
    "Duties & Taxes": 889527.41,
    "Provisions": 6045945.44,
    "Sundry Creditors": 1791403.84,
    "Gratuity Payable": 0.0,
    "Uday Pasricha_Reimbursements": 200000.0,
    "Branch / Divisions": 1434961.82,
    "Permaweld Mumbai A/c": 1434961.82,
    "Suspense A/c": 306036.82,
    "Suspense": 306036.82,
    "Profit & Loss A/c": 5382675.21,
    "Fixed Assets": 4516983.29,
    "ACCUMULATED DEPRECIATION - COMPUTER": 2828212.41,
    "ACCUMULATED DEPRECIATION - DEMO EQUIPMENTS": 416851.77,
    "ACCUMULATED DEPRECIATION - FURNITURE & FIXTURES": 774906.66,
    "ACCUMULATED DEPRECIATION - GENERATOR": 101180.0,
    "ACCUMULATED DEPRECIATION - LAB EQUIPMENTS": 186771.0,
    "ACCUMULATED DEPRECIATION - OFFICE EQUIPMENT": 1184898.34,
    "ACCUMULATED DEPRECIATION - SERVICE EQUIPMENT": 8232439.09,
    "ACCUMULATED DEPRECIATION - VEHICLES": 2584142.17,
    "COMPUTER": 2950445.84,
    "DEMO EQUIPMENT": 439831.0,
    "FURNITURE & FIXTURES": 785592.0,
    "GENERATOR SET": 106504.0,
    "LAB EQUIPMENT- OIL TESTING": 196601.0,
    "OFFICE EQUIPMENT": 1260548.99,
    "SERVICE EQUIPMENT": 9962618.9,
    "VEHICLE": 5124243.0,
    "Investments": 4879305.7,
    "HDFC Life Group Variable Employee Benefit Plan": 4879305.7,
    "Current Assets": 54651129.69,
    "Closing Stock": 10990460.93,
    "Deposits (Asset)": 20079478.94,
    "Loans & Advances (Asset)": 3769981.33,
    "Sundry Debtors": 11904747.67,
    "Cash-in-hand": 105702.0,
    "Bank Accounts": 296878.82,
    "Deferred Tax Asset": 2403880.0,
    "Unbilled Debtors": 5100000.0,
    "Misc. Expenses (ASSET)": 0.0
  },
  "customers": {
    "total": 55,
    "matched": 55,
    "mismatched": [],
    "app_only": [],
    "tally_only": [],
    "all_match": true
  },
  "app_payables_billwise": 6495946.58,
  "app_sales": {
    "fy_total": 86349105.02000001,
    "month_total": 1256124.81,
    "max_sale_date": "2026-12-09"
  },
  "app_stock": 16249586.02,
  "tally_pnl": {
    "status": "success",
    "from_date": "20260401",
    "to_date": "20261212",
    "categories": [
      {
        "name": "Sales Accounts",
        "amount": 71341062.49,
        "details": []
      },
      {
        "name": "Cost of Sales :",
        "amount": -38689143.37,
        "details": [
          {
            "name": "Opening Stock",
            "amount": -18179262.38
          },
          {
            "name": "Add: Purchase Accounts",
            "amount": -30800499.92
          },
          {
            "name": "Less: Closing Stock",
            "amount": -10990460.93
          },
          {
            "name": "Direct Expenses",
            "amount": -699842.0
          }
        ]
      },
      {
        "name": "Indirect Incomes",
        "amount": 1178311.64,
        "details": []
      },
      {
        "name": "Indirect Expenses",
        "amount": -30032351.74,
        "details": []
      },
      {
        "name": "Tax Expenses",
        "amount": 0.0,
        "details": []
      }
    ],
    "sales": 71341062.49,
    "cost_of_sales": -38689143.37,
    "indirect_income": 1178311.64,
    "indirect_expenses": -30032351.74,
    "tax_expenses": 0.0,
    "gross_profit": 32651919.119999997,
    "net_profit": 3797879.0199999996,
    "profit_note": "gross_profit/net_profit are Tally's own category totals added together exactly as Tally's own P&L report structures them (Gross Profit = Sales Accounts + Cost of Sales; Net Profit = Gross Profit + Indirect Incomes + Indirect Expenses + Tax Expenses) \u2014 this export has no separate pre-computed profit tag of its own. None (not 0) means the categories needed were not present in Tally's response for this period."
  },
  "app_pnl": {
    "status": "PROVISIONAL",
    "period": "2026-27",
    "pnl_confirmation": null,
    "data_source": "tally",
    "period_from": "2026-04-01",
    "period_to": "2026-12-12",
    "total_revenue": 71341062.49,
    "billing_revenue": null,
    "sales_revenue": 71341062.49,
    "total_collected": null,
    "total_outstanding": null,
    "cogs": 38689143.37,
    "gross_profit": 32651919.119999997,
    "gp_margin": 45.768759225553836,
    "salaries_est": null,
    "rent_est": null,
    "admin_est": null,
    "travel_expenses": null,
    "total_opex": 30032351.74,
    "ebitda": 3797879.0199999996,
    "ebitda_margin": 5.32355264618095,
    "tax_est": 0.0,
    "net_profit": 3797879.0199999996,
    "np_margin": 5.32355264618095,
    "monthly_revenue": {},
    "total_invoices": null,
    "emp_count": null,
    "rev_per_emp": null,
    "collection_pct": null,
    "indirect_income": 1178311.64,
    "categories": [
      {
        "name": "Sales Accounts",
        "amount": 71341062.49,
        "details": []
      },
      {
        "name": "Cost of Sales :",
        "amount": -38689143.37,
        "details": [
          {
            "name": "Opening Stock",
            "amount": -18179262.38
          },
          {
            "name": "Add: Purchase Accounts",
            "amount": -30800499.92
          },
          {
            "name": "Less: Closing Stock",
            "amount": -10990460.93
          },
          {
            "name": "Direct Expenses",
            "amount": -699842.0
          }
        ]
      },
      {
        "name": "Indirect Incomes",
        "amount": 1178311.64,
        "details": []
      },
      {
        "name": "Indirect Expenses",
        "amount": -30032351.74,
        "details": []
      },
      {
        "name": "Tax Expenses",
        "amount": 0.0,
        "details": []
      }
    ],
    "stock_movement_note": {
      "label": "FOR ACCOUNTANT REVIEW \u2014 not an official profit figure",
      "opening_stock_date": "2026-03-31",
      "opening_stock_value": 18129429.2,
      "closing_stock_date": "2026-12-12",
      "closing_stock_value": 16249586.02,
      "stock_value_change": -1879843.1799999997,
      "note": "Tally's own Stock Summary report (reliably date-scoped, unlike the P&L's 'Closing Stock' line \u2014 see reference/TALLY_ONLY_MODE_PROGRESS.md) shows stock-in-hand fell from Rs 18,129,429.20 on 2026-03-31 to Rs 16,249,586.02 on 2026-12-12 \u2014 a change of Rs 1,879,843.18 that is NOT reflected in Tally's own P&L for this period (its 'Opening Stock' and 'Closing Stock' lines are reported as identical, which they should not be). If so, YTD net profit as shown is likely overstated by approximately this amount \u2014 needs the accountant's confirmation, never treated as official until then."
    }
  },
  "rows": [
    {
      "figure": "Last voucher date",
      "app": "2026-12-09",
      "tally": "2026-12-09",
      "verdict": "MATCH",
      "diff": null,
      "rel": null,
      "note": "max across every voucher type, both sides"
    },
    {
      "figure": "Outstanding headline (Sundry Debtors)",
      "app": 11904747.67,
      "tally": 11904747.67,
      "verdict": "MATCH",
      "diff": 0.0,
      "rel": 0.0,
      "note": "Tally Balance Sheet ledger balance"
    },
    {
      "figure": "Outstanding bill-wise total",
      "app": 12105264.51,
      "tally": 12105264.51,
      "verdict": "MATCH",
      "diff": 0.0,
      "rel": 0.0,
      "note": null
    },
    {
      "figure": "Open bills",
      "app": 96,
      "tally": 96,
      "verdict": "MATCH",
      "diff": null,
      "rel": null,
      "note": null
    },
    {
      "figure": "Customers with outstanding",
      "app": 55,
      "tally": 55,
      "verdict": "MATCH",
      "diff": null,
      "rel": null,
      "note": null
    },
    {
      "figure": "**Every customer, app vs Tally**",
      "app": "55 of 55",
      "tally": 55,
      "verdict": "MATCH",
      "diff": null,
      "rel": null,
      "note": null
    },
    {
      "figure": "Total payables (Sundry Creditors)",
      "app": 1791403.84,
      "tally": 1791403.84,
      "verdict": "MATCH",
      "diff": 0.0,
      "rel": 0.0,
      "note": null
    },
    {
      "figure": "Sales FY 2026-27",
      "app": 86349105.02000001,
      "tally": 86391585.02,
      "verdict": "WITHIN_KNOWN_GAP",
      "diff": -42479.9999999851,
      "rel": 0.0004917145575017614,
      "note": "analytics store v_sales_vouchers vs Tally Sales Register"
    },
    {
      "figure": "Sales Dec 2026 (to date)",
      "app": 1256124.81,
      "tally": 1256124.81,
      "verdict": "MATCH",
      "diff": 0.0,
      "rel": 0.0,
      "note": null
    },
    {
      "figure": "Stock closing value",
      "app": 16249586.02,
      "tally": 16249586.02,
      "verdict": "MATCH",
      "diff": 0.0,
      "rel": 0.0,
      "note": "Stock Summary, all groups (sum of absolute group values)"
    },
    {
      "figure": "P&L net profit",
      "app": 3797879.0199999996,
      "tally": 3797879.0199999996,
      "verdict": "MATCH",
      "diff": 0.0,
      "rel": 0.0,
      "note": "app source: tally; the app reads Tally's own P&L here, so this row checks for a silent fallback"
    }
  ],
  "overall": "WITHIN_KNOWN_GAP"
}
```

</details>
