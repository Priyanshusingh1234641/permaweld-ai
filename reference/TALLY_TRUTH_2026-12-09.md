# Tally truth baseline — 2026-12-09

Read-only. Every figure below came from a live TallyPrime request on
2026-12-09, sequential and throttled, each one explicitly scoped with
`SVFROMDATE`/`SVTODATE` and `SVCURRENTCOMPANY`. No Tally data was
modified. This file is the reference the app is checked against, not a
copy of what the app already believed.

## Company identity

| | |
|---|---|
| Tally UI shows | `Permaweld Private Limited 2026-27 (Schedule Backup)` |
| Tally's **HTTP/ODBC layer reports** | `Permaweld Private Limited 2026-27` |
| Canonical identity used for storage | `Permaweld Private Limited 2026-27` |
| Companies loaded | **exactly one** |
| Books start | 1-Apr-2026 |
| Host / port | localhost:9000, Client/Server = Both, ODBC = Yes |

The `(Schedule Backup)` suffix the restore added is **a UI label only** —
Tally's data interface answers with the clean name. So
`canonical_company_name()` is a no-op here and
`remember_wire_company_name()` registers no translation. There is no
split-history risk from this restore: records land under the same
`source_company` identity they always have.

## ⚠️ TallyPrime Educational mode silently falsifies "as on" dates

**This is the single most important finding of the day, and it was not
previously documented.** `reference/TALLY_ACCURACY_MATRIX.md` notes
"TallyPrime EDU" in passing but never identified the date restriction.

TallyPrime Educational mode honours `SVTODATE` **only when the day of
month is 1, 2 or 31**. For any other date it does **not** error — it
silently returns the report **as on the end of the books period**
(31-Mar-2027), i.e. all data.

Proven live. Same request repeated 6× is deterministic, so this is a
rule, not a flake:

| `to_date` | Day | Sundry Debtors returned | Honoured? |
|---|---:|---:|---|
| 2026-08-30 | 30 | 13,887,990.71 | fallback |
| 2026-08-31 | 31 | 14,381,170.01 | **real** |
| 2026-10-02 | 02 | 21,593,633.58 | **real** |
| 2026-10-30 | 30 | 13,887,990.71 | fallback |
| 2026-10-31 | 31 | 16,034,084.15 | **real** |
| 2026-11-01 | 01 | 16,034,084.15 | **real** |
| 2026-11-02 | 02 | 16,128,098.83 | **real** |
| 2026-11-03 | 03 | 13,887,990.71 | fallback |
| 2026-11-30 | 30 | 13,887,990.71 | fallback |
| 2026-12-01 | 01 | 14,954,524.11 | **real** |
| 2026-12-02 | 02 | 15,120,283.11 | **real** |
| 2026-12-03 / 05 / 07 / 09 | — | 13,887,990.71 | fallback |
| 2027-01-31 | 31 | 13,887,990.71 | = fallback |
| **2027-03-31** (books end) | 31 | **13,887,990.71** | **= fallback** |

The last two rows identify what the fallback *is*: requesting the books
end returns the identical value, so **fallback = as on books end = all
data**. Every 30-day month-end (Apr/Jun/Sep/Nov) therefore silently
returns today's all-data figure instead of that month's close — which is
why a naive month-by-month series is non-monotonic and repeats
13,887,990.71 to the exact paisa.

### What this does and does not break

**Does NOT break — current-state figures are correct.** All vouchers end
7-Dec-2026, so "as on books end" ≡ "as on 7-Dec-2026" ≡ everything. The
app asks for `to_date = today`, gets the fallback, and the fallback *is*
the right answer to "what is owed / held right now".

**DOES break — every historical "as on" query.** "What was owed on
30-Sep?" returns today's number. Month-end trend lines, ageing as of a
past date, and any period comparison keyed on a non-1/2/31 date are
silently wrong, with no error anywhere.

### Which reports are affected

| Report family | Honours `SVTODATE`? | Evidence |
|---|---|---|
| Balance Sheet group totals | **No** — day 1/2/31 only | table above |
| Stock Summary total value | **No** — day 1/2/31 only | 8,480,342.83 repeats on every refused date |
| Bills Receivable | **No** — day 1/2/31 only | 30-Nov and 7-Dec both return the 91-bill fallback |
| **Voucher Register** (all types) | **Yes — correctly** | `to=20261130` → 423 rows, max 20261130; `to=20261202` → 430 rows, max 20261202; `to=20261231` → still 430 rows, max **20261202** (no invented data) |

Voucher registers are trustworthy and genuinely date-scoped. This is why
the voucher baseline below can be relied on, and why a voucher sync is
safe to run.

## First / last voucher date

| | |
|---|---|
| First voucher, FY 2026-27 | **2026-04-01** |
| Last voucher, FY 2026-27 | **2026-12-07** (a Receipt, and a Contra) |
| Last **Sales** voucher | **2026-12-02** |
| Total vouchers, FY 2026-27 | **2,578** |

The last *Sales* voucher being 2-Dec while the last voucher overall is
7-Dec matters: "the app's last voucher date must equal Tally's" has two
different right answers depending on the entity, and a check that
compares a sales-derived date against 7-Dec will report a false failure.

## Voucher counts and totals by type — FY 2026-27 (1-Apr-2026 → 7-Dec-2026)

Amounts are the absolute sum of each voucher's own amount, as returned by
the Voucher Register.

| Voucher type | Count | Total amount | First | Last |
|---|---:|---:|---|---|
| Contra | 71 | 63,891,805.83 | 2026-04-02 | 2026-12-07 |
| Credit Note | 9 | 1,389,842.48 | 2026-04-09 | 2026-09-04 |
| DELIVERY CHALLAN | 2 | 33,991.60 | 2026-06-15 | 2026-07-25 |
| Debit Note | 1 | 383,500.00 | 2026-07-17 | 2026-07-17 |
| Journal | 785 | 30,684,087.18 | 2026-04-01 | 2026-12-03 |
| Payment | 836 | 80,244,448.59 | 2026-04-01 | 2026-12-05 |
| Purchase | 34 | 34,477,714.61 | 2026-04-20 | 2026-11-27 |
| Receipt | 404 | 82,132,790.01 | 2026-04-02 | 2026-12-07 |
| Sales | 430 | 49,557,088.02 | 2026-04-01 | 2026-12-02 |
| Stock Journal | 6 | 0.00 | 2026-07-28 | 2026-11-01 |
| **Total** | **2,578** | **342,795,268.31** | **2026-04-01** | **2026-12-07** |

The 14 other voucher types Tally defines (Attendance, Job Work In/Out
Order, Material In/Out, Memorandum, Payroll, Physical Stock, Purchase
Order, Receipt Note, Rejections In/Out, Reversing Journal, Sales Order)
returned **zero** vouchers for this FY — genuinely empty, not an error.

Stock Journal's 0.00 total is expected: a stock journal moves quantity
between godowns without a monetary amount on the voucher.

## Voucher counts by month — FY 2026-27

| Month | Contra | Cr Note | Dly Chln | Dr Note | Journal | Payment | Purchase | Receipt | Sales | Stk Jrnl | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-04 | 6 | 2 | – | – | 125 | 108 | 4 | 48 | 46 | – | 339 |
| 2026-05 | 4 | – | – | – | 109 | 102 | 2 | 39 | 62 | – | 318 |
| 2026-06 | 5 | 2 | 1 | – | 95 | 118 | 3 | 39 | 42 | – | 305 |
| 2026-07 | 5 | 2 | 1 | 1 | 88 | 104 | 3 | 58 | 54 | 1 | 317 |
| 2026-08 | 5 | 2 | – | – | 89 | 99 | 3 | 42 | 51 | 1 | 292 |
| 2026-09 | 11 | 1 | – | – | 84 | 102 | 8 | 62 | 53 | 3 | 324 |
| 2026-10 | 19 | – | – | – | 110 | 116 | 5 | 52 | 57 | – | 359 |
| 2026-11 | 14 | – | – | – | 78 | 79 | 6 | 56 | 58 | 1 | 292 |
| 2026-12 | 2 | – | – | – | 7 | 8 | – | 8 | 7 | – | 32 |
| **Total** | **71** | **9** | **2** | **1** | **785** | **836** | **34** | **404** | **430** | **6** | **2,578** |

December is a partial month (data ends 7-Dec), hence the low counts.

## Balance Sheet group totals

As on **books end (all data, ≡ 7-Dec-2026)**, from Tally's own Balance
Sheet with `EXPLODEFLAG=Yes`. `raw_amount` is Tally's signed schedule
presentation; the amount shown is its absolute value.

| Group | Amount | Tally's signed value |
|---|---:|---:|
| **Sundry Debtors** | **13,887,990.71** | −13,887,990.71 |
| **Sundry Creditors** | **1,706,449.04** | +1,706,449.04 |
| **Bank Accounts** | **1,620,899.82** | −1,620,899.82 |
| Bank OD A/c | 7,461,649.01 | +7,461,649.01 |
| **Cash-in-hand** | **80,702.00** | −80,702.00 |
| **Closing Stock** | **10,990,460.93** | −10,990,460.93 |
| Current Assets | 57,883,616.73 | −57,883,616.73 |
| Current Liabilities | 9,006,984.04 | +9,006,984.04 |
| Profit & Loss A/c | 5,304,838.49 | +5,304,838.49 |
| Fixed Assets | 4,480,984.29 | −4,480,984.29 |
| Suspense A/c | 24,212.59 | +24,212.59 |

Note: the group is spelled **`Cash-in-hand`** (lowercase `h`), not
`Cash-in-Hand`. Checked — the codebase already uses the correct spelling
(`agent_core/tally_history/non_customer_ledgers.py:41`) and
`TRACKED_GROUPS` only covers Sundry Debtors/Creditors, so nothing is
currently affected. Recorded so a future lookup uses the right form: a
capitalised spelling would match no group and read as zero or "not
available" rather than raising.

51 exploded lines were returned in total; the rest are Fixed-Asset and
accumulated-depreciation sub-groups not relevant to this baseline.

## Stock closing value — two Tally reports disagree by ₹25.10 L

Both figures below are **all-data** (same effective date, 7-Dec-2026),
so this gap is **not** a date-scoping artifact:

| Source | Closing stock value |
|---|---:|
| Balance Sheet → `Closing Stock` | **10,990,460.93** |
| `Stock Summary` report, sum of top-level group totals | **8,480,342.83** |
| **Difference** | **2,510,118.10** |

This is Tally disagreeing with itself about the same concept, and it is
the leading candidate for the stock gap reported by the 7 PM Daily
Business Report. It is recorded here as an open item, not yet explained.

For reference, the Stock Summary total **is** date-scoped on honoured
dates and does move: 18,037,156.56 as on 31-Mar-2026 vs 8,480,342.83
all-data.

## Outstanding receivables — the two sources, and their constant gap

| Basis (all honoured dates) | Sundry Debtors (ledger) | Bills Receivable (register) | Gap |
|---|---:|---:|---:|
| all-data (books end ≡ 7-Dec-2026) | 13,887,990.71 | 13,947,851.11 | **59,860.40** |
| as on 2-Dec-2026 | 15,120,283.11 | 15,180,143.51 | **59,860.40** |
| as on 1-Dec-2026 | 14,954,524.11 | 15,014,384.51 | **59,860.40** |

The gap is **constant to the paisa across three independent dates**. That
is strong evidence it is a single stable structural item — unallocated
on-account receipts/advances, exactly the mechanism
`reference/OUTSTANDING_HEADLINE_SOURCE.md` describes — and **not** a
parser bug, a sign error, a period artifact or a double-count.

Bill-wise detail, all-data: **91 open bills**, 20 critical (>90 days
overdue) worth 1,038,158.52, 16 high-risk (46–90 days).

The movement between dates is real and consistent: 98 bills /
15,180,143.51 as on 2-Dec falls to 91 bills / 13,947,851.11 all-data,
i.e. 7 bills cleared and ~₹12.3 L collected between 3-Dec and 7-Dec —
matched by real Receipt vouchers running through 2026-12-07.

## Payables

| Source | Amount |
|---|---:|
| Sundry Creditors (Balance Sheet) | 1,706,449.04 |

Bills Payable was not re-pulled in this baseline pass; the receivables
side was the priority. The large payables divergence documented in
`reference/OUTSTANDING_HEADLINE_SOURCE.md` (402% as of 2026-12-07)
predates this restored dataset and must be re-measured against it before
being quoted again.

## Operational note — Tally intermittently answers `'Unknown Company'`

Reproduced **twice** on 2026-12-09, both times on the first request of a
freshly-started process: `get_company_name()` returned the literal string
`'Unknown Company'`, so `verify_target_company()` correctly raised
`CompanyMismatchError` and aborted. Immediately re-probing 8× in a row
succeeded 8/8, so it is transient, not a misconfiguration.

Consequence, confirmed in the live data this morning: the 10:00 IST
Balance Sheet refresh hit this state, Tally returned a well-formed report
that simply contained none of this company's groups, and
`balance_sheet_totals.fetch_and_store()` reported `status: "OK"` while
storing nothing — leaving the previous day's receivables **headline** in
place with no error in the sync result, the logs or the UI. Fixed on
2026-12-09; see `tests/test_balance_sheet_totals_sync.py`.

Any unattended Tally entry point needs verify-with-retry rather than a
single attempt.

## Method

- Company identity confirmed with an un-stamped request
  (`inject_company=False`) so the answer reflects what Tally actually has
  open rather than what the app configured.
- Every subsequent request ran inside `target_company_context()` on the
  verified company.
- Sequential only, 1.2–1.5 s between requests. No concurrent Tally
  access; the app's own scheduled syncs had not run since
  2026-12-08 05:37 UTC, so nothing competed for Tally's single HTTP
  worker.
- `get_outstanding_bills(limit=None)` for bill-wise totals — the default
  `limit=30` caps only the returned rows, never `total_outstanding` /
  `total_bills`.
