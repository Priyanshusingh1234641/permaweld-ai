# OUTSTANDING_DATA_FLOW.md

## From Phase 2 documentation

**Issue number**: Preflight Issue 8 (`PHASE2_PREFLIGHT_REPORT.md`), high severity, live impact.
**Source data**: `data/desk3_accounts/outstanding_data.xlsx`.
**Affected file**: `smart_accounts.py::load_outstanding()` (line 175) →
`calculate_outstanding_analysis()`.
**Current calculation path**: `fastapi_service/routers/accounts.py::outstanding()` →
`smart_accounts.calculate_outstanding_analysis()` → `smart_accounts.load_outstanding()`.
**Endpoint path**: `GET /api/accounts/outstanding` (Express) →
`GET /accounts/outstanding` (FastAPI).
**Expected value** (per Phase 2's independent finding): ~₹1.75 crore. Actual live value:
₹0.

---

## Complete traced data flow

### Step 1 — Actual data source
FILE: `data/desk3_accounts/outstanding_data.xlsx`
Two sheets, confirmed via `pd.ExcelFile(...).sheet_names`: `['Bills Receivable', 'Sheet1']`.

- **"Bills Receivable"** (sheet index 0): raw client/invoice-level data. True header row is
  at **raw row index 0** — confirmed by direct dump: `Date, Ref. No., Party's Name,
  [unlabeled category column], Pending, (< 30 days ), 30 to 60 days, 60 to 90 days,
  90 to 180 days, 180 to 360 days`. 75 real data rows follow (row indices 1–75), the last
  dated 2026-06-12 (Demo Customer 14).
- **"Sheet1"** (sheet index 1, confusingly also literally named "Sheet1"): contains an
  Excel PivotTable, starting at raw row index 14, columns 4–10. Header row (within the
  pivot) reads `Row Labels, Sum of (< 30 days ), Sum of 30 to 60 days, Sum of 60 to 90
  days, Sum of 90 to 180 days, Sum of 180 to 360 days, Grand total`. 6 rows follow: 5
  product categories (EED-Non Refinary, EED-Refinary, Magna, Omega, Valve) + 1 "Total" row.

### Step 2 — Loader (the broken path)
FILE: `smart_accounts.py`
FUNCTION: `load_outstanding()` (lines 163–237)
INPUT: `OUTSTANDING_FILE` = `data/desk3_accounts/outstanding_data.xlsx`
LINE 175: `df = xl.parse(sheet, header=1)` — parses the **"Bills Receivable"** sheet with
row index **1** treated as the header.
OUTPUT (confirmed empirically this session): a DataFrame whose "columns" are the literal
**data values** of raw row index 1 (the first real transaction), because that row was
misidentified as the header:
`['2025-07-30 00:00:00', 'PMB/25-26/O-142', 'Demo Customer 31', 'Omega', '13338',
'Unnamed: 5', 'Unnamed: 6', 'Unnamed: 7', 'Unnamed: 8', '13338.1']`
COLUMN NAMES: none resemble the real header text — no column contains the substring
"pending" (confirmed: `any('pending' in c.lower() for c in df.columns)` → `False`).
ROW COUNT: 74 (one fewer than the real 75, since row index 1 was consumed as a — wrong —
header instead of being a data row).

### Step 3 — Data parsing / column mapping (still inside `load_outstanding()`)
FUNCTION: same function, lines 182–199 (`col_map` construction + `df.rename`)
INPUT: the malformed 74-row DataFrame from Step 2.
LOGIC: iterates real columns looking for substrings like `"pending"`, `"party"`, `"ref"`,
etc. to rename them to `pending_amount`, `client_name`, `ref_no`, etc.
OUTPUT: **`col_map` ends up empty for every meaningful field** — none of the malformed
column names (which are data values, not header text) match any of the keyword checks.
`pending_amount`, `client_name`, and every aging-bucket column are never created.
COLUMN NAMES: unchanged from Step 2's malformed set.
ROW COUNT: 74 (unchanged), further reduced by the "remove header rows" logic at lines
226–229 IF a `client_name` column happened to exist — it doesn't here, so that filter is
a no-op in the broken path.

### Step 4 — `smart_accounts.py` calculation
FUNCTION: `calculate_outstanding_analysis()` (lines 505–555)
INPUT: the malformed DataFrame from Step 3 (no `pending_amount` column).
LOGIC (line 529): `total_out = df["pending_amount"].sum() if "pending_amount" in
df.columns else 0` — the condition is False, so `total_out = 0`. Line 532–537 (aging
buckets): same pattern, `aging = {}` since none of `days_0_30`...`days_360_plus` exist
either.
OUTPUT: `{"total_outstanding": 0, "od_limit": ..., "od_pct": 0, "od_free": od_limit,
"critical_amount": 0, "critical_count": 0, "overdue_count": 74, "top_outstanding": [],
"aging": {}}` — confirmed empirically this session (`total_outstanding: 0`, `aging: {}`,
`critical_count: 0`).
ROW COUNT: `overdue_count = len(df) = 74` (the only field that isn't silently zeroed,
since it doesn't depend on the missing columns — but it's a meaningless count against
malformed rows, not "74 clients with real overdue amounts").

### Step 5 — FastAPI
FILE: `fastapi_service/routers/accounts.py`
FUNCTION: `outstanding()` (calls `smart_accounts.calculate_outstanding_analysis()` inside
a `get_or_set(..., ttl=600, ...)` cache wrapper)
INPUT: nothing (no request params)
OUTPUT: the `{"total_outstanding": 0, ...}` dict from Step 4, cached for 600 seconds,
returned as-is at `GET /accounts/outstanding`.

### Step 6 — Express
FILE: `server/src/routes/accounts.routes.ts`
HANDLER: `GET /outstanding` → `cachedGet("accounts:outstanding", "/accounts/outstanding")`
(10-minute Express-side cache on top of FastAPI's own 600s cache — two stacked caches,
both caching the same wrong zero).
OUTPUT: passes the FastAPI response through unchanged to the browser at
`GET /api/accounts/outstanding`.

---

## Authoritative data source (Step 3 of the investigation)

DATA SOURCE: **`data/desk3_accounts/outstanding_data.xlsx`, "Bills Receivable" sheet**
(client/invoice-level detail) — this IS the authoritative source; there is no separate,
more-authoritative system this data derives from within this repository. (Tally has its
own outstanding concept — see `utils/tally_loader.py`'s
`load_tally_outstanding()`/`get_tally_outstanding_summary()` — but that reads a
*different* file, `data/tally_exports/tally_outstanding.xlsx`, which **does not exist on
disk** per Phase 1's audit. The Excel file investigated here is the one and only
outstanding data source actually present and actually feeding the live
`/api/accounts/outstanding` endpoint's call chain.)
FILE / DATABASE: `data/desk3_accounts/outstanding_data.xlsx` (single file, two sheets).
LAST UPDATED: file system modified-time confirmed this session — most recent transaction
row dated 2026-06-12 (about 3 months before today's date, 2026-09-03).
TOTAL RECORDS: 75 individual bill/invoice rows in "Bills Receivable"; 5 category rows +
1 total row in the "Sheet1" pivot summary.
RELEVANT FIELDS: `Date`, `Ref. No.`, `Party's Name`, an unlabeled product-category
column, `Pending` (the receivable amount), and 5 aging-bucket columns
(`< 30`, `30–60`, `60–90`, `90–180`, `180–360` days). No `>360 days` column exists in
this file at all — not a bug, simply not present in the current snapshot (all 75 rows'
aging amounts fall within the 5 buckets that do exist).

## Header row investigation (Step 4 of the investigation)

Expected Header Row (what the code assumes): raw row index **1** (`header=1`).
Actual Header Row (where it really is): raw row index **0** — confirmed by direct
inspection: row 0 reads `Date | Ref. No. | Party's Name | [blank] | Pending | (< 30
days ) | 30 to 60 days | 60 to 90 days | 90 to 180 days | 180 to 360 days`; row 1 is
already real transaction data (Demo Customer 31, ₹13,338, dated 2025-07-30).
Columns Expected by Code: anything containing `"pending"`, `"party"`/`"name"`, `"ref"`,
`"< 30"`, `"30 to 60"`, etc. (the `col_map` keyword list, lines 184–197).
Columns Actually Loaded (with `header=1`): the literal values of row 1 — a date string,
a ref number, a party name, a category, an amount, and several blank/"Unnamed" columns —
none of which contain any of the expected keyword substrings.
No extra title rows, no merged cells, and no duplicate column names were found in this
file — the sole defect is the hardcoded `header=1` not matching this file's actual
(single, clean) header row at index 0.
