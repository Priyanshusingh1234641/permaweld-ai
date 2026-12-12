# After-Tally-restore run — 2026-12-12

Produced by `scripts/after_tally_restore.py` at 2026-12-12T17:32:34.705391+00:00.
FY `2026-27`, throttle 1.3s.

| Phase | Result |
|---|---|
| verify-tally | ✅ ok |
| sync | ✅ ok |
| verify-app | ✅ ok |
| eval | ✅ ok |

## verify-tally

<details><summary>Raw detail</summary>

```json
{
  "port_open": true,
  "tally_http_responding": true,
  "company_name_probes": [
    "Permaweld Private Limited 2026-27",
    "Permaweld Private Limited 2026-27",
    "Permaweld Private Limited 2026-27"
  ],
  "company_name": "Permaweld Private Limited 2026-27",
  "companies_loaded": [
    "Permaweld Private Limited 2026-27"
  ],
  "companies_loaded_count": 1,
  "configured_companies": [
    {
      "name": "Permaweld Private Limited (from 1-Apr-24)",
      "from": "2024-04-01",
      "to": "2025-07-23"
    },
    {
      "name": "Permaweld Private Limited 2025-2026",
      "from": "2025-04-01",
      "to": "2026-03-31"
    },
    {
      "name": "Permaweld Private Limited 2026-27",
      "from": "2026-04-01",
      "to": null
    }
  ],
  "configured_default": "Permaweld Private Limited 2026-27",
  "canonical_of_company_name": "Permaweld Private Limited 2026-27",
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
  "tally_last_voucher_date": "2026-12-09"
}
```

</details>

## sync

<details><summary>Raw detail</summary>

```json
{
  "fy": "2026-27",
  "from_date": "20260401",
  "to_date": "20261212",
  "dry_run": false,
  "master_data_sync": {
    "status": "OK",
    "started_at": "2026-12-12T17:34:01.236960+00:00",
    "completed_at": "2026-12-12T17:34:38.154001+00:00",
    "records_fetched": 5644,
    "records_added": 5643,
    "duplicates_skipped": 1,
    "errors": [],
    "by_entity": [
      {
        "entity_type": "company",
        "records_fetched": 1,
        "records_added": 1,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 1
      },
      {
        "entity_type": "group",
        "records_fetched": 123,
        "records_added": 123,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 123
      },
      {
        "entity_type": "voucher_type",
        "records_fetched": 24,
        "records_added": 24,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 24
      },
      {
        "entity_type": "stock_group",
        "records_fetched": 11,
        "records_added": 11,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 11
      },
      {
        "entity_type": "stock_category",
        "records_fetched": 0,
        "records_added": 0,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 0
      },
      {
        "entity_type": "unit",
        "records_fetched": 22,
        "records_added": 22,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 22
      },
      {
        "entity_type": "godown",
        "records_fetched": 1,
        "records_added": 1,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 1
      },
      {
        "entity_type": "cost_centre",
        "records_fetched": 870,
        "records_added": 870,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 870
      },
      {
        "entity_type": "cost_category",
        "records_fetched": 43,
        "records_added": 43,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 43
      },
      {
        "entity_type": "currency",
        "records_fetched": 1,
        "records_added": 1,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 1
      },
      {
        "entity_type": "tax_unit",
        "records_fetched": 2,
        "records_added": 2,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 2
      },
      {
        "entity_type": "ledger_master",
        "records_fetched": 4258,
        "records_added": 4257,
        "duplicates_skipped": 1,
        "errors": [],
        "overridden": 4257
      },
      {
        "entity_type": "stock_item_master",
        "records_fetched": 288,
        "records_added": 288,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 288
      }
    ],
    "source_company": "Permaweld Private Limited 2026-27"
  },
  "stock_master_sync": {
    "status": "OK",
    "started_at": "2026-12-12T17:34:39.642177+00:00",
    "completed_at": "2026-12-12T17:34:45.846601+00:00",
    "source_company": "Permaweld Private Limited 2026-27",
    "records_fetched": 3323,
    "records_added": 3322,
    "duplicates_skipped": 1,
    "errors": [],
    "by_entity": [
      {
        "entity_type": "stock_item_current",
        "records_fetched": 288,
        "records_added": 288,
        "duplicates_skipped": 0,
        "errors": [],
        "overridden": 288
      },
      {
        "entity_type": "ledger_outstanding",
        "records_fetched": 3035,
        "records_added": 3034,
        "duplicates_skipped": 1,
        "errors": [],
        "overridden": 3034
      }
    ]
  },
  "full_fy_ingestion": {
    "summary": {
      "status": "OK",
      "started_at": "2026-12-12T17:34:47.710139+00:00",
      "completed_at": "2026-12-12T17:45:48.839889+00:00",
      "records_fetched": 2938,
      "records_added": 1197,
      "duplicates_skipped": 1741,
      "errors": [],
      "by_entity": [
        {
          "entity_type": "sales",
          "records_fetched": 436,
          "records_added": 305,
          "duplicates_skipped": 131,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 142.68
        },
        {
          "entity_type": "purchase",
          "records_fetched": 34,
          "records_added": 11,
          "duplicates_skipped": 23,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 16.36
        },
        {
          "entity_type": "stock",
          "records_fetched": 8,
          "records_added": 0,
          "duplicates_skipped": 8,
          "errors": [],
          "duration_seconds": 1.72
        },
        {
          "entity_type": "outstanding",
          "records_fetched": 96,
          "records_added": 0,
          "duplicates_skipped": 96,
          "errors": [],
          "duration_seconds": 27.77
        },
        {
          "entity_type": "payable",
          "records_fetched": 225,
          "records_added": 0,
          "duplicates_skipped": 225,
          "errors": [],
          "duration_seconds": 86.98
        },
        {
          "entity_type": "balance_sheet_totals",
          "records_fetched": 2,
          "records_added": 2,
          "duplicates_skipped": 0
        },
        {
          "entity_type": "receipt",
          "records_fetched": 407,
          "records_added": 276,
          "duplicates_skipped": 131,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 116.27
        },
        {
          "entity_type": "payment",
          "records_fetched": 847,
          "records_added": 465,
          "duplicates_skipped": 382,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 116.3
        },
        {
          "entity_type": "journal",
          "records_fetched": 799,
          "records_added": 110,
          "duplicates_skipped": 689,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 138.57
        },
        {
          "entity_type": "contra",
          "records_fetched": 74,
          "records_added": 25,
          "duplicates_skipped": 49,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 5.08
        },
        {
          "entity_type": "sales_return",
          "records_fetched": 9,
          "records_added": 3,
          "duplicates_skipped": 6,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 6.44
        },
        {
          "entity_type": "purchase_return",
          "records_fetched": 1,
          "records_added": 0,
          "duplicates_skipped": 1,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 2.65
        }
      ],
      "source_company": "Permaweld Private Limited 2026-27"
    },
    "detail": {
      "status": "OK",
      "started_at": "2026-12-12T17:45:49.493706+00:00",
      "completed_at": "2026-12-12T17:55:13.747192+00:00",
      "records_fetched": 2615,
      "records_added": 0,
      "duplicates_skipped": 2615,
      "errors": [],
      "by_entity": [
        {
          "entity_type": "sales_detail",
          "records_fetched": 437,
          "records_added": 0,
          "duplicates_skipped": 437,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 148.45
        },
        {
          "entity_type": "purchase_detail",
          "records_fetched": 34,
          "records_added": 0,
          "duplicates_skipped": 34,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 18.09
        },
        {
          "entity_type": "sales_return_detail",
          "records_fetched": 9,
          "records_added": 0,
          "duplicates_skipped": 9,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 6.66
        },
        {
          "entity_type": "purchase_return_detail",
          "records_fetched": 1,
          "records_added": 0,
          "duplicates_skipped": 1,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 2.66
        },
        {
          "entity_type": "receipt_detail",
          "records_fetched": 407,
          "records_added": 0,
          "duplicates_skipped": 407,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 128.2
        },
        {
          "entity_type": "payment_detail",
          "records_fetched": 847,
          "records_added": 0,
          "duplicates_skipped": 847,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 120.69
        },
        {
          "entity_type": "journal_detail",
          "records_fetched": 800,
          "records_added": 0,
          "duplicates_skipped": 800,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 131.97
        },
        {
          "entity_type": "contra_detail",
          "records_fetched": 74,
          "records_added": 0,
          "duplicates_skipped": 74,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 5.41
        },
        {
          "entity_type": "stock_journal_detail",
          "records_fetched": 6,
          "records_added": 0,
          "duplicates_skipped": 6,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 2.06
        }
      ],
      "source_company": "Permaweld Private Limited 2026-27"
    },
    "status": "OK"
  },
  "voucher_reconciliation": {
    "sales": {
      "entity_type": "sales",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 436,
      "fetched_key_count": 436,
      "skipped_other_company": 1547,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "purchase": {
      "entity_type": "purchase",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 34,
      "fetched_key_count": 34,
      "skipped_other_company": 88,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "receipt": {
      "entity_type": "receipt",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 407,
      "fetched_key_count": 407,
      "skipped_other_company": 1540,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "payment": {
      "entity_type": "payment",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 847,
      "fetched_key_count": 847,
      "skipped_other_company": 3121,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "journal": {
      "entity_type": "journal",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 799,
      "fetched_key_count": 799,
      "skipped_other_company": 1183,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "contra": {
      "entity_type": "contra",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 74,
      "fetched_key_count": 74,
      "skipped_other_company": 145,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "sales_return": {
      "entity_type": "sales_return",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 9,
      "fetched_key_count": 9,
      "skipped_other_company": 26,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    },
    "purchase_return": {
      "entity_type": "purchase_return",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 1,
      "fetched_key_count": 1,
      "skipped_other_company": 1,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [],
      "applied": true,
      "records_removed": 0
    }
  },
  "cross_company_overlap_removed": {
    "sales": 305,
    "purchase": 11,
    "receipt": 276,
    "payment": 465,
    "journal": 110,
    "contra": 25,
    "sales_return": 3,
    "purchase_return": 0,
    "sales_detail": 0,
    "purchase_detail": 0,
    "receipt_detail": 0,
    "payment_detail": 0,
    "journal_detail": 0,
    "contra_detail": 0
  },
  "analytics_rebuild": {
    "status": "OK",
    "rebuilt_at": "2026-12-12T17:56:36.371395+00:00",
    "db_path": "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\analytics_store\\analytics.duckdb",
    "tables": {
      "sales": {
        "row_count": 1678,
        "source": "tally_history:sales",
        "updated_at": "2026-12-12T17:37:09.134853+00:00"
      },
      "purchase": {
        "row_count": 109,
        "source": "tally_history:purchase",
        "updated_at": "2026-12-12T17:37:25.474073+00:00"
      },
      "receipt": {
        "row_count": 1667,
        "source": "tally_history:receipt",
        "updated_at": "2026-12-12T17:41:18.452169+00:00"
      },
      "payment": {
        "row_count": 3501,
        "source": "tally_history:payment",
        "updated_at": "2026-12-12T17:43:14.805934+00:00"
      },
      "sales_return": {
        "row_count": 29,
        "source": "tally_history:sales_return",
        "updated_at": "2026-12-12T17:45:44.879068+00:00"
      },
      "purchase_return": {
        "row_count": 2,
        "source": "tally_history:purchase_return",
        "updated_at": "2026-12-09T05:49:44.183884+00:00"
      },
      "journal": {
        "row_count": 1868,
        "source": "tally_history:journal",
        "updated_at": "2026-12-12T17:45:33.304274+00:00"
      },
      "gst_monthly": {
        "row_count": 32,
        "source": "tally_history:gst_detail",
        "updated_at": "2026-12-05T02:36:01.564123+00:00"
      },
      "sales_detail_lines": {
        "row_count": 1958,
        "source": "tally_history:sales_detail",
        "updated_at": "2026-12-12T17:06:01.165023+00:00"
      },
      "purchase_detail_lines": {
        "row_count": 101,
        "source": "tally_history:purchase_detail",
        "updated_at": "2026-12-09T05:52:50.653683+00:00"
      },
      "ledger_master": {
        "row_count": 4458,
        "source": "tally_history:ledger_master",
        "updated_at": "2026-12-12T17:34:34.173471+00:00"
      },
      "ledger_outstanding": {
        "row_count": 3034,
        "source": "tally_history:ledger_outstanding (latest run, Permaweld Private Limited 2026-27)",
        "updated_at": "2026-12-12T17:34:45.815840+00:00"
      },
      "outstanding": {
        "row_count": 96,
        "source": "tally_history:outstanding (latest run, Permaweld Private Limited 2026-27)",
        "updated_at": "2026-12-12T17:37:56.255087+00:00"
      },
      "payable": {
        "row_count": 225,
        "source": "tally_history:payable (latest run, Permaweld Private Limited 2026-27)",
        "updated_at": "2026-12-12T17:39:23.233671+00:00"
      },
      "stock_item_current": {
        "row_count": 290,
        "source": "tally_history:stock_item_current",
        "updated_at": "2026-12-12T17:34:41.619209+00:00"
      },
      "stock_item_master": {
        "row_count": 290,
        "source": "tally_history:stock_item_master",
        "updated_at": "2026-12-12T17:34:37.033182+00:00"
      },
      "tenders": {
        "row_count": 194,
        "source": "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\desk2_tender\\tender_data.xlsx",
        "updated_at": "2026-07-07T05:49:50+00:00"
      },
      "quotations": {
        "row_count": 111,
        "source": "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\quotations\\quote_log.json",
        "updated_at": "2026-12-10T11:21:23.653884+00:00"
      },
      "dispatch": {
        "row_count": 3,
        "source": "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\dispatch_log.json",
        "updated_at": "2026-12-03T02:53:56.171103+00:00"
      },
      "customers": {
        "row_count": 1017,
        "source": "customer_identity:canonical",
        "updated_at": "2026-12-12T17:55:04.330208+00:00"
      },
      "suppliers": {
        "row_count": 391,
        "source": "tally_history:ledger_master",
        "updated_at": "2026-12-12T17:34:34.173471+00:00"
      },
      "products": {
        "row_count": 290,
        "source": "tally_history:stock_item_current",
        "updated_at": "2026-12-12T17:34:41.619209+00:00"
      },
      "sales_tax": {
        "row_count": 1685,
        "source": "tally_history:sales_detail",
        "updated_at": "2026-12-12T17:06:01.165023+00:00"
      },
      "purchase_tax": {
        "row_count": 111,
        "source": "tally_history:purchase_detail",
        "updated_at": "2026-12-09T05:52:50.653683+00:00"
      },
      "balance_sheet_totals": {
        "row_count": 2,
        "source": "tally_balance_sheet",
        "updated_at": "2026-12-12T17:39:23.503444+00:00"
      }
    },
    "errors": []
  }
}
```

</details>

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
| Sales FY 2026-27 <br>*analytics store v_sales_vouchers vs Tally Sales Register* | 86,391,585.02 | 86,391,585.02 | ✅ |
| Sales Dec 2026 (to date) | 1,256,124.81 | 1,256,124.81 | ✅ |
| Stock closing value <br>*Stock Summary, all groups (sum of absolute group values)* | 16,249,586.02 | 16,249,586.02 | ✅ |
| P&L net profit <br>*app source: tally; the app reads Tally's own P&L here, so this row checks for a silent fallback* | 3,797,879.02 | 3,797,879.02 | ✅ |

Customers: 55 of 55 match.

<details><summary>Raw detail</summary>

```json
{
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
    "fy_total": 86391585.02000001,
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
      "app": 86391585.02000001,
      "tally": 86391585.02,
      "verdict": "MATCH",
      "diff": 1.4901161193847656e-08,
      "rel": 1.7248394262471255e-16,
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
  "overall": "MATCH"
}
```

</details>

## eval

<details><summary>Raw detail</summary>

```json
{
  "passed": 110,
  "total": 110,
  "failures": []
}
```

</details>
