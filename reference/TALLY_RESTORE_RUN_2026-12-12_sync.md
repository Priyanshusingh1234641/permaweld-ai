# After-Tally-restore run — 2026-12-12

Produced by `scripts/after_tally_restore.py` at 2026-12-12T16:52:35.499550+00:00.
FY `2026-27`, throttle 1.3s.

| Phase | Result |
|---|---|
| sync | ✅ ok |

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
    "started_at": "2026-12-12T16:52:36.370019+00:00",
    "completed_at": "2026-12-12T16:53:14.310534+00:00",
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
        "overridden": 4255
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
    "started_at": "2026-12-12T16:53:14.905651+00:00",
    "completed_at": "2026-12-12T16:53:21.102097+00:00",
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
      "started_at": "2026-12-12T16:53:22.955085+00:00",
      "completed_at": "2026-12-12T17:03:36.619375+00:00",
      "records_fetched": 2938,
      "records_added": 87,
      "duplicates_skipped": 2851,
      "errors": [],
      "by_entity": [
        {
          "entity_type": "sales",
          "records_fetched": 436,
          "records_added": 9,
          "duplicates_skipped": 427,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 138.19
        },
        {
          "entity_type": "purchase",
          "records_fetched": 34,
          "records_added": 0,
          "duplicates_skipped": 34,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 14.89
        },
        {
          "entity_type": "stock",
          "records_fetched": 8,
          "records_added": 8,
          "duplicates_skipped": 0,
          "errors": [],
          "duration_seconds": 1.81
        },
        {
          "entity_type": "outstanding",
          "records_fetched": 96,
          "records_added": 8,
          "duplicates_skipped": 88,
          "errors": [],
          "duration_seconds": 26.67
        },
        {
          "entity_type": "payable",
          "records_fetched": 225,
          "records_added": 5,
          "duplicates_skipped": 220,
          "errors": [],
          "duration_seconds": 70.97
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
          "records_added": 5,
          "duplicates_skipped": 402,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 118.6
        },
        {
          "entity_type": "payment",
          "records_fetched": 847,
          "records_added": 17,
          "duplicates_skipped": 830,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 104.88
        },
        {
          "entity_type": "journal",
          "records_fetched": 799,
          "records_added": 30,
          "duplicates_skipped": 769,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 123.99
        },
        {
          "entity_type": "contra",
          "records_fetched": 74,
          "records_added": 3,
          "duplicates_skipped": 71,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 5.0
        },
        {
          "entity_type": "sales_return",
          "records_fetched": 9,
          "records_added": 0,
          "duplicates_skipped": 9,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 5.88
        },
        {
          "entity_type": "purchase_return",
          "records_fetched": 1,
          "records_added": 0,
          "duplicates_skipped": 1,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 2.46
        }
      ],
      "source_company": "Permaweld Private Limited 2026-27"
    },
    "detail": {
      "status": "OK",
      "started_at": "2026-12-12T17:03:37.437134+00:00",
      "completed_at": "2026-12-12T17:12:47.560139+00:00",
      "records_fetched": 2615,
      "records_added": 57,
      "duplicates_skipped": 2558,
      "errors": [],
      "by_entity": [
        {
          "entity_type": "sales_detail",
          "records_fetched": 437,
          "records_added": 7,
          "duplicates_skipped": 430,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 144.96
        },
        {
          "entity_type": "purchase_detail",
          "records_fetched": 34,
          "records_added": 0,
          "duplicates_skipped": 34,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 17.56
        },
        {
          "entity_type": "sales_return_detail",
          "records_fetched": 9,
          "records_added": 0,
          "duplicates_skipped": 9,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 6.76
        },
        {
          "entity_type": "purchase_return_detail",
          "records_fetched": 1,
          "records_added": 0,
          "duplicates_skipped": 1,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 2.43
        },
        {
          "entity_type": "receipt_detail",
          "records_fetched": 407,
          "records_added": 5,
          "duplicates_skipped": 402,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 113.23
        },
        {
          "entity_type": "payment_detail",
          "records_fetched": 847,
          "records_added": 15,
          "duplicates_skipped": 832,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 113.04
        },
        {
          "entity_type": "journal_detail",
          "records_fetched": 800,
          "records_added": 27,
          "duplicates_skipped": 773,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 144.32
        },
        {
          "entity_type": "contra_detail",
          "records_fetched": 74,
          "records_added": 3,
          "duplicates_skipped": 71,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 5.31
        },
        {
          "entity_type": "stock_journal_detail",
          "records_fetched": 6,
          "records_added": 0,
          "duplicates_skipped": 6,
          "errors": [],
          "from_date_used": "20260401",
          "duration_seconds": 2.45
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
      "would_remove": 1,
      "in_window_count": 132,
      "fetched_key_count": 436,
      "skipped_other_company": 1548,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [
        {
          "stable_record_key": "72526c6183b2385b6848b49375a46b09413bc8874c7ef1a02796054f1a7eee06",
          "date": "2026-11-13",
          "voucher_no": "PMB/26-27/CM-102",
          "vch_type": "Sales",
          "party": "I O C L - MATHURA",
          "amount": 110854.0
        }
      ],
      "applied": true,
      "records_removed": 1
    },
    "purchase": {
      "entity_type": "purchase",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 23,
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
      "would_remove": 3,
      "in_window_count": 134,
      "fetched_key_count": 407,
      "skipped_other_company": 1540,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [
        {
          "stable_record_key": "2f2ebdbb137af22e107758e47e4c82fbe92d28f3237c3eb4b3706db300bc48aa",
          "date": "2026-11-29",
          "voucher_no": "458",
          "vch_type": "Receipt",
          "party": "HYDERABAD SECURITY & OFFSET PRINTERS LTD",
          "amount": 151627.0
        },
        {
          "stable_record_key": "ac0a18a78dfeabbf9ada8375f2f8931713decd7687a79f0803e16d769202d041",
          "date": "2026-12-04",
          "voucher_no": "465",
          "vch_type": "Receipt",
          "party": "JAI BALAJI CONTROL GEARS PVT. LTD.",
          "amount": 159300.0
        },
        {
          "stable_record_key": "4776461e5c71ebea05994d254a247a18d3a384f9c6986bd5b61d3e63690e2a16",
          "date": "2026-12-05",
          "voucher_no": "468",
          "vch_type": "Receipt",
          "party": "HDFC BANK",
          "amount": 330249.41
        }
      ],
      "applied": true,
      "records_removed": 3
    },
    "payment": {
      "entity_type": "payment",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 12,
      "in_window_count": 394,
      "fetched_key_count": 847,
      "skipped_other_company": 3121,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [
        {
          "stable_record_key": "a6c07d6493d0a503ae7b810fbe3d0c100e9dfbc1658a9893e2ab12af40a455cf",
          "date": "2026-11-23",
          "voucher_no": "942",
          "vch_type": "Payment",
          "party": "Relax Fire Safety Solutions",
          "amount": 3103.0
        },
        {
          "stable_record_key": "ee50e1cc93aaceda5639c4917f836f88d6024d2a02899b9caf6acae1e7089c0c",
          "date": "2026-04-01",
          "voucher_no": "950",
          "vch_type": "Payment",
          "party": "HDFC BANK",
          "amount": 56837.0
        },
        {
          "stable_record_key": "9df7d11391dee22070e3df889d412080a59bbbf83563160d98763d81d9803017",
          "date": "2026-04-21",
          "voucher_no": "950",
          "vch_type": "Payment",
          "party": "AXIS BANK A/c -87569",
          "amount": 49.14
        },
        {
          "stable_record_key": "1285551720e9135a735cad132978775b65f00842dd786f44f9a3eac0fd0efb51",
          "date": "2026-09-10",
          "voucher_no": "636",
          "vch_type": "Payment",
          "party": "INFIFLEX TECHNOLOGIES PVT LTD",
          "amount": 117547.0
        },
        {
          "stable_record_key": "c1a8d9ab20179f92290c21aa39dd517e50cceacd91b40bf6f80b63f4df431d9a",
          "date": "2026-10-15",
          "voucher_no": "679",
          "vch_type": "Payment",
          "party": "Teamglobal Logistics Pvt Ltd",
          "amount": 57169.0
        },
        {
          "stable_record_key": "b27d8489ebe670c4d034cce140189fcc65ec53a021e4de17aa14e7a4a6110355",
          "date": "2026-11-03",
          "voucher_no": "898",
          "vch_type": "Payment",
          "party": "Punam Textiles",
          "amount": 124740.0
        },
        {
          "stable_record_key": "7bdec2f0848a491a7e4e5474aebea1d0ec3a36775628c0b875eb368fa8825bda",
          "date": "2026-11-04",
          "voucher_no": "894",
          "vch_type": "Payment",
          "party": "Oriental Insurance Co Ltd",
          "amount": 21005.0
        },
        {
          "stable_record_key": "620c0aad488a0297a400a9994af7e7707d525fc0d5c80ad3281d8cad1fa578a9",
          "date": "2026-11-06",
          "voucher_no": "922",
          "vch_type": "Payment",
          "party": "VRL LOGISTICS LIMITED",
          "amount": 5459.0
        },
        {
          "stable_record_key": "5ef49d81db7d33149a901251f7f4c6edf4f327ba80083602fd2f17aff118f85e",
          "date": "2026-11-30",
          "voucher_no": "955",
          "vch_type": "Payment",
          "party": "SBI CC A/C  (45512747627)",
          "amount": 37400.0
        },
        {
          "stable_record_key": "53f97e6af79196abefc9d03be5cbc3e3de67eb403e894a631e8982c98e9caa8d",
          "date": "2026-12-01",
          "voucher_no": "968",
          "vch_type": "Payment",
          "party": "VRL LOGISTICS LIMITED",
          "amount": 3928.0
        }
      ],
      "applied": true,
      "records_removed": 12
    },
    "journal": {
      "entity_type": "journal",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 18,
      "in_window_count": 707,
      "fetched_key_count": 799,
      "skipped_other_company": 1183,
      "skipped_out_of_window": 0,
      "refused_reason": null,
      "stale_samples": [
        {
          "stable_record_key": "5d67a20a3bcf13b3afbedea550e01a76137cccc75feff450d5572145ad722be3",
          "date": "2026-11-30",
          "voucher_no": "2026-27/JV/773",
          "vch_type": "Journal",
          "party": "N S YATISH",
          "amount": 38610.0
        },
        {
          "stable_record_key": "3ad4a0a0907d2be4408466ba4bcb64a09c495f785706a2bf787102507253b8d1",
          "date": "2026-11-30",
          "voucher_no": "2026-27/JV/774",
          "vch_type": "Journal",
          "party": "M.A. CHANDRASHEKAR",
          "amount": 38610.0
        },
        {
          "stable_record_key": "1039e3b5c6bff7911ee7833a5130b0ce5576417fada02b7a9bdf40ad4b6ba2b7",
          "date": "2026-04-01",
          "voucher_no": "2026-27/JV/775",
          "vch_type": "Journal",
          "party": "TOYOTA KIRLOSKAR MOTOR PVT LTD",
          "amount": 120.0
        },
        {
          "stable_record_key": "e18e7d15e92cd17ce12e463e4572e1e47a3a097649d61b8f40a41666ce701411",
          "date": "2026-05-15",
          "voucher_no": "2026-27/JV/663",
          "vch_type": "Journal",
          "party": "HOTEL MALLIGI PRIVATE LIMITED",
          "amount": 9729.0
        },
        {
          "stable_record_key": "714d2aa91cbed1803590598eea0c82eddc4581cfd6f1202e0186ce038c5fdf62",
          "date": "2026-07-09",
          "voucher_no": "2026-27/JV/442",
          "vch_type": "Journal",
          "party": "4S Enterprises",
          "amount": 150.0
        },
        {
          "stable_record_key": "425659d84b6f59e140effd77458446572cc8882cdc1323cee3cb9435dcf28ce0",
          "date": "2026-10-01",
          "voucher_no": "2026-27/JV/510",
          "vch_type": "Journal",
          "party": "NISARGA PRINTERS",
          "amount": 26642.0
        },
        {
          "stable_record_key": "886562d4d0a3f0aa4c7d4a80f1749c3fe907817fe67f1f4e8f8109712c1e115b",
          "date": "2026-10-01",
          "voucher_no": "2026-27/JV/520",
          "vch_type": "Journal",
          "party": "Prathap Residency",
          "amount": 3801.0
        },
        {
          "stable_record_key": "481ba1bbb95f092580a1cafb4765edafb47810325c56f8423d048795be8475e8",
          "date": "2026-10-16",
          "voucher_no": "2026-27/JV/519",
          "vch_type": "Journal",
          "party": "CHALUKYA DELUXE",
          "amount": 945.0
        },
        {
          "stable_record_key": "7dde817f3f73ca2ae15d9c26961d776ab5161431af05ee6ed5e0ea414a9dd2ff",
          "date": "2026-10-22",
          "voucher_no": "2026-27/JV/513",
          "vch_type": "Journal",
          "party": "FedEX",
          "amount": 4872.22
        },
        {
          "stable_record_key": "1a8744cadd9b2bb4539d0de0a76bf75730369dad336b856a472e76fc8e9ed3e7",
          "date": "2026-10-31",
          "voucher_no": "2026-27/JV/475",
          "vch_type": "Journal",
          "party": "N S YATISH",
          "amount": 42471.0
        }
      ],
      "applied": true,
      "records_removed": 18
    },
    "contra": {
      "entity_type": "contra",
      "source_company": "Permaweld Private Limited 2026-27",
      "from_date": "2026-04-01",
      "to_date": "2026-12-12",
      "would_remove": 0,
      "in_window_count": 49,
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
      "in_window_count": 6,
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
    "sales": 1,
    "purchase": 0,
    "receipt": 0,
    "payment": 0,
    "journal": 0,
    "contra": 0,
    "sales_return": 0,
    "purchase_return": 0,
    "sales_detail": 0,
    "purchase_detail": 0,
    "receipt_detail": 0,
    "payment_detail": 0,
    "journal_detail": 1,
    "contra_detail": 0
  },
  "analytics_rebuild": {
    "status": "OK",
    "rebuilt_at": "2026-12-12T17:14:11.692091+00:00",
    "db_path": "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\analytics_store\\analytics.duckdb",
    "tables": {
      "sales": {
        "row_count": 1677,
        "source": "tally_history:sales",
        "updated_at": "2026-12-12T16:55:39.985261+00:00"
      },
      "purchase": {
        "row_count": 108,
        "source": "tally_history:purchase",
        "updated_at": "2026-12-09T05:38:40.947386+00:00"
      },
      "receipt": {
        "row_count": 1667,
        "source": "tally_history:receipt",
        "updated_at": "2026-12-12T16:59:33.084061+00:00"
      },
      "payment": {
        "row_count": 3501,
        "source": "tally_history:payment",
        "updated_at": "2026-12-12T17:01:17.997576+00:00"
      },
      "sales_return": {
        "row_count": 29,
        "source": "tally_history:sales_return",
        "updated_at": "2026-12-05T02:03:35.936403+00:00"
      },
      "purchase_return": {
        "row_count": 2,
        "source": "tally_history:purchase_return",
        "updated_at": "2026-12-09T05:49:44.183884+00:00"
      },
      "journal": {
        "row_count": 1868,
        "source": "tally_history:journal",
        "updated_at": "2026-12-12T17:03:21.893089+00:00"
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
        "updated_at": "2026-12-12T16:53:10.373439+00:00"
      },
      "ledger_outstanding": {
        "row_count": 3034,
        "source": "tally_history:ledger_outstanding (latest run, Permaweld Private Limited 2026-27)",
        "updated_at": "2026-12-12T16:53:21.061084+00:00"
      },
      "outstanding": {
        "row_count": 96,
        "source": "tally_history:outstanding (latest run, Permaweld Private Limited 2026-27)",
        "updated_at": "2026-12-12T16:56:24.528149+00:00"
      },
      "payable": {
        "row_count": 225,
        "source": "tally_history:payable (latest run, Permaweld Private Limited 2026-27)",
        "updated_at": "2026-12-12T16:57:35.494020+00:00"
      },
      "stock_item_current": {
        "row_count": 290,
        "source": "tally_history:stock_item_current",
        "updated_at": "2026-12-12T16:53:16.742601+00:00"
      },
      "stock_item_master": {
        "row_count": 290,
        "source": "tally_history:stock_item_master",
        "updated_at": "2026-12-12T16:53:13.165897+00:00"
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
        "updated_at": "2026-12-12T17:12:37.734190+00:00"
      },
      "suppliers": {
        "row_count": 391,
        "source": "tally_history:ledger_master",
        "updated_at": "2026-12-12T16:53:10.373439+00:00"
      },
      "products": {
        "row_count": 290,
        "source": "tally_history:stock_item_current",
        "updated_at": "2026-12-12T16:53:16.742601+00:00"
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
        "updated_at": "2026-12-12T16:57:35.781909+00:00"
      }
    },
    "errors": []
  }
}
```

</details>
