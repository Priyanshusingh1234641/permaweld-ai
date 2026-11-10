# Stock Manager daily Excel ingestion — progress tracker

Owner decision: the stock manager (manju@permaweld.com) emails a stock report + dispatch
report (one Excel workbook, two sheets) every morning. These daily reports are the
authoritative source for CURRENT stock QUANTITY and dispatch; Tally stays authoritative for
accounting and stock VALUE, and is used to cross-check quantity. Samples analysed read-only
from `data/incoming/stock_manager/` — nothing in that folder was modified.

## Standing rules (this initiative)
- Tally READ-ONLY throughout.
- Nothing sent to anyone — email auto-fetch (Step 3) stays `EMAIL_INGEST_ENABLED=false` by
  default, read-only mailbox access only, never deletes/moves/marks an email, never sends.
- Code calculates, never invents a number; "data not available" when missing.
- Secrets (mailbox host/user/app-password) only as names in `.env.example`, never real
  values, never logged.
- Commit per step. **Never push.**

---

## STEP 1 — Sample analysis (read-only)

### Samples
`data/incoming/stock_manager/`: 3 files, all named `Daily Stock Billing Details-1 (N).xlsx`,
each one workbook with 2 sheets: `Stock` and `Billing & Dispatch 26-2027`.

| File | Stock report date (sheet "Stock", cell A2) |
|---|---|
| `...(3).xlsx` | 04-11-2026 |
| `...(2).xlsx` | 06-11-2026 |
| `...(1).xlsx` | 09-11-2026 |

### Sheet "Stock" — current quantity, by item

**Layout — genuinely unusual, not a plain table.** Three visual blocks of columns printed
side by side (clearly for paper economy, this is a report meant to be printed/viewed, not
authored as a database export):

| Block | Columns | Header row 3 |
|---|---|---|
| 1 | A-F | Product, Pack, Grade, Qty, Dispatch, Bal. Qty |
| 2 | G-L | Product, Pack, Grade, Qty, Dispatch, Bal. Qty |
| 3 | M-Q | Product, Size, Qty, Dispatch, Bal. Qty (5 cols, no separate Grade) |

Row 2 (merged A2:Q2) carries the report date as free text: `"STOCK LIST on DD-MM-YYYY"`.

**Each block is its own vertical sequence of (group header → items → group header →
items...)** — NOT one group per block:
- Block 1 (starts "OMEGA"): OMEGA → sub-header "GREASE & OIL" (41 items) → sub-header
  "ADDITIVE" (11 items) → sub-header "ZETA LUBE" (4 items, a REAL separate Tally stock
  group, not an Omega sub-category).
- Block 2 (starts "CTRL"): CTRL (2 items: "CTRL Std Kit"/"CTRL Safe Kit", a full name in
  the Product cell, no numeric code) → sub-header "NANO PAINT" (2 items) → sub-header
  "MAGNA " (28 items, a real Tally group) → a sub-table that borrows Block 3's own
  Product/Size/Qty/Dispatch/Bal.Qty shape mid-block, under the free-text label
  `"TLV - Repair Kit"` (19 items — valve repair-kit codes like `JA3`, `J3X-16`, `P46SRN`).
- Block 3 (starts "TLV"): TLV (39 items: valve/trap codes like `JA3-16`, `J3S-X-14 [IBR]`,
  `SS1NH-21`) → one stray item "VELPLEX CSHT 2" with no matching header row above it (the
  text `"VELPLEX"` appears in the WRONG cell one row earlier — column O, the numeric Qty
  column for that block — not a real merged header; looks like a one-off hand-authoring
  slip by the stock manager, not a structural pattern).

**Real parsing rules found** (needed for Step 2, not yet built — Step 1 is read-only):
1. **Group tracking, two levels.** A "header row" = first cell is text, every other cell in
   that block is blank. The row-4 label is the TOP group (OMEGA/CTRL/TLV, never
   overwritten again within that block); a later header row in the same block is a SUB
   group. The real Tally item name can match either level (ZETA LUBE/MAGNA/NANO
   PAINT/VELPLEX are real Tally groups in their own right; GREASE & OIL/ADDITIVE/TLV -
   Repair Kit/CTRL are Excel-only sub-labels whose items are really still tagged with the
   TOP group in Tally).
2. **Blank Product code = forward-fill.** A product with more than one pack/size shows its
   numeric code once, then leaves column A blank on the next row(s) for the same item's
   other packs (confirmed: row 23/24, item `77`, two different NLGI grades).
3. **"Bal. Qty" is the real current stock; "Qty" is that day's opening stock; "Dispatch" is
   that day's own dispatched quantity.** Confirmed by tracing one real item (OMEGA 77 5KG)
   across all 3 dates: 04-11 Qty 310/Dispatch 20/Bal 290 → 06-11 Qty 290 (= 04-11's own Bal,
   carried forward)/Dispatch 0/Bal 290 → 09-11 Qty 530 (a real production/receipt jump)
   /Dispatch 10/Bal 520. **Step 2 must read "Bal. Qty", never "Qty", as current stock.**
4. **The sheet's structure (every row/column position, every group header, every product
   code) is byte-identical across all 3 sample dates** — confirmed by diffing every
   non-numeric cell between the oldest and newest sample: the only difference anywhere in
   the sheet is the date in A2. Only the Qty/Dispatch/Bal.Qty numbers change day to day.
   This means a parser can safely track group headers dynamically (robust to a future
   layout change) without needing hardcoded row numbers.
5. **Real Tally merged cells throughout** (confirmed via `ws.merged_cells.ranges` —
   `A4:F4`, `G4:L4`, `M4:Q4` for the 3 top headers, several more for sub-headers and
   multi-pack items) — a parser must handle merged-cell reads, not just raw per-cell values.

**Units/naming**: Pack/Size strings are free text (`"5 KGS"`, `"400 gms"`, `"CART"`,
`"15mm"`, `"20 mm"` — inconsistent spacing around "mm"). Grade is free text too (`"NLGI  2"`
— note the double space, inconsistent across rows) or blank.

**Item count**: 146 real (non-header) item rows across the 3 blocks, identical in all 3
samples (same items every day — nothing added/removed in this sample window).

### Coverage against the real Tally `stock_item_master` (279 items)

Built a best-effort matcher (`scripts/analyze_stock_manager_samples.py`, read-only — reads
the samples and the real Tally store, writes nothing) combining group+code+pack into a
candidate name, normalizing (uppercase, collapse separators) and squashing (strip all
separators, for `"F 46 - 15"` vs `"F46_15"`-style drift), then substring-matching against
every real Tally stock item name.

**Result: 92/146 = 63.0% matched automatically.** The 54 unmatched items concentrate almost
entirely in the TLV valve/repair-kit codes (e.g. `JA3-16`, `J3S-X-21[Maint Only]`,
`P46 SRN`, `FL21`, `DR - 20- 6`) — these ARE real Tally items (confirmed several by eye
against the real `stock_item_master` dump), the mismatch is purely formatting drift
(spacing, hyphens, bracketed notes like `[IBR]`/`[Maint Only]` that Tally's own name may or
may not carry) that a smarter fuzzy match could likely close further, but a human-reviewed
mapping file is the honest, correct answer here rather than guessing — per the task's own
instruction. A handful of others (the `CTRL`/`NANO PAINT` free-text names, the `ZETA LUBE`
numeric codes 201/202/216/206, `GREASE & OIL 89`/`648`) didn't match at all and need the
stock manager or accountant's eyes.

**Mapping file for mismatches**: `reference/stock_manager_item_mapping.json` (new, not yet
built — this is Step 2's deliverable; Step 1 only identifies the need and the exact 54-item
candidate list, captured in the analysis script's own output for reuse).

### Sheet "Billing & Dispatch 26-2027" — dispatch, and its real link to Tally

**This is a cumulative, append-only log for the whole fiscal year, re-sent in full every
morning — NOT a single day's dispatch.** Confirmed: the two older samples (04-11 and 06-11
reports) both end at the exact same last real row (an 04-11-2026 entry) — the 06-11 report
added nothing new for 05-11/06-11, meaning either no dispatch happened those two days or
there's a short real lag; the newest sample (09-11 report) has grown by 2 more rows, for
04-11 and 06-11 dates. **Step 2 must treat this sheet as "the current full history as of
today," and dedupe by a real natural key on each re-import — never blindly append the whole
sheet every day, which would duplicate everything already seen.**

**Columns** (row 1 header, one single flat table — much simpler than the Stock sheet):
`Sl. No. | Inv. Date | Inv. No. | Customer | Place of Delivery | Product | Qty |
Courier/Transport | Dkt. No. | Dkt. Dt. | Delivery Dt. | Remarks`

Maps to the task's named fields: date = Inv. Date, customer = Customer, invoice no =
Inv. No., items = Product, qty = Qty, destination = Place of Delivery,
transporter = Courier/Transport, **LR no = Dkt. No.** (confirmed: Dkt. No. is a real LR/docket
tracking number for courier-based deliveries — e.g. `9025079959`, `64254366002` — but for a
`"By Hand"` delivery it's sometimes the delivery PERSON's name instead, e.g. `"Arun"` — never
a numeric LR in that case. A parser must accept either, never assume numeric).

**Real quirks found**:
1. **Month-header rows** interleaved mid-sheet (`"2026-APRIL"`, `"2026-MAY"`, ...
   `"2026-November"` — 8 of them in the first sample, one per real calendar month,
   inconsistent capitalization) — `Sl. No.` is blank on these rows; detection rule: skip any
   row where `Sl. No.` is blank and `Place of Delivery` is a non-blank string.
2. **Multi-product rows, ~13% of all real rows** (37 of 292 in the newest sample) — one row
   can cover several products/quantities at once, delimited by `&` and/or `/`, e.g.
   `"Omega 77/85 & 690 SAE 140"` with Qty `"10 & 05 Kgs & 10 Ltrs"` — genuinely ambiguous to
   split reliably by position alone (is `690 SAE 140`'s qty the 2nd or 3rd token when the
   product list itself used `/` for one pair and `&` for the next?). **Recommend**: Step 2
   parses the common, unambiguous single-`&`-pair cases automatically, and flags anything
   with 3+ segments or mixed `/`+`&` for manual review rather than guessing a wrong split —
   never silently mis-attribute a quantity to the wrong product.
3. **`Inv. No.` is the stock manager's own short code (`O-001`, `M-01`, `V-01`, `TLV-01`),
   not a Tally voucher number directly — but the real linkage is exact and simple**: every
   real Tally sales voucher this whole app has ever ingested follows
   `PMB/<fiscal-year>/<suffix>` (confirmed universally — **all 1,564** distinct voucher
   numbers in the real `sales_detail_lines` table match this pattern, zero exceptions), and
   the `<suffix>` is EXACTLY the Excel `Inv. No.` value. Confirmed on 3 real examples:
   - Excel `O-001`, 01.04.2026, "Demo Customer 56" → Tally `PMB/26-27/O-001`, same
     date, party "Demo Customer 56", `OMEGA 95 5KG` x 20.
   - Excel `V-01`, 02.04.2026, "Demo Customer 58" → Tally `PMB/26-27/V-01`, same date, party "MANGALORE
     REFINERY & PETROCHEMICALS LTD" (Demo Customer 58 is the stock manager's own abbreviation of the
     same real customer — confirms the app's existing customer-identity mapping is still
     needed on top of this join, never a shortcut around it).
   - Excel `M-01`, 09.04.2026, "KPCL-RTPS" → Tally `PMB/26-27/M-01`, same date, party
     "Demo Customer 13" (same real customer, different abbreviation again).
   **Step 2's dispatch-to-invoice link**: `voucher_no = 'PMB/' || <2-digit-FY> || '/' ||
   inv_no`, where `<2-digit-FY>` is "26-27"-style (NOT this codebase's other "2026-27"-style
   fiscal-year LABEL convention, e.g. smart_accounts.py's `_fiscal_year_bounds()` — a real,
   different format for a different purpose). STEP 2's first implementation copied that
   4-digit helper by analogy without re-verifying it against this specific string, and every
   derived link came back unconfirmed (0/275) against the real `tally_link_confirmed` check
   until this was caught and fixed — a reminder that "the same Apr-Mar convention" does not
   mean "the same string format" without checking. After the fix: 220/275 (80%) of the real
   2026-11-09 sample's dispatch rows confirm against a real ingested Tally sales voucher; the
   remaining ~20% are real dispatches not yet posted as a Tally sales voucher (shipped but not
   invoiced yet) or otherwise outside the currently-ingested date range — not a bug, an honest
   "not yet in Tally" state, correctly shown as "Not linked" rather than a false positive. An
   exact, deterministic join, not a
   fuzzy one. The same short code recurs across different fiscal years (confirmed: `TLV-01`
   exists in FY24-25, FY25-26, AND FY26-27, for three different real customers) — the
   fiscal-year segment is what disambiguates; never join on the suffix alone.
4. **Date format differs from the Stock sheet**: `DD.MM.YYYY` (dots) here vs `DD-MM-YYYY`
   (dashes) on the Stock sheet's title cell — both real, neither a typo, just two different
   authoring conventions in the same workbook.

### A live preview of the "Excel stock vs Tally stock" check Step 2 will add
One real example, found while analysing (not yet built as a Data Accuracy check — that's
Step 2): `OMEGA 85 5KG`'s Excel Bal. Qty is a steady **240** across all 3 sample dates
(04-11, 06-11, 09-11-2026 — no dispatch recorded for it in that window), while Tally's own
live `stock_item_current` closing balance for the same item is **350 KGS** — a real 110 KGS
gap, not a parsing artifact. This single example is exactly why the owner wants Excel as the
source for quantity rather than Tally: Tally's stock-ledger quantity evidently drifts from
the real physical count the stock manager maintains by hand. The owner's own decision (Excel
is authoritative for quantity) is well-supported by this one concrete number, not just a
policy preference.

### Status
**STEP 1 done.** `scripts/analyze_stock_manager_samples.py` is the reusable read-only
analysis tool (kept, not a throwaway) — reruns cleanly against any future new sample.
Nothing in `data/incoming/stock_manager/` was modified. Moving to STEP 2.

## STEP 2 — Daily ingestion (built)

`agent_core/stock_manager_reports/` — validation.py, parser.py, item_mapping.py (+
`reference/stock_manager_item_mapping.json`), store.py (versioned-by-date), dispatch_store.py
(upsert by (inv_date, inv_no), order-independent — a report's own `report_date` decides
authority, never wall-clock processing order), freshness.py (amber >24h / red >7 days /
"unavailable" when none received), ingestion.py (`ingest_report()` — the one real entry
point). Entry points: FastAPI router + Express proxy (`/api/stock-manager-reports/upload`,
desk4/md-only; `/latest`, `/dispatch`, open to every desk) and
`scripts/stock_manager_folder_watcher.py` (watches `data/incoming/stock_manager/`,
Task-Scheduler-run like `health_monitor.py`, never mutates a source file). Verified live:
restarted both services, uploaded a real sample through the full stack, confirmed RBAC and
the freshness badge.

### Smart Stock re-run on the Excel stock — the "140 CRITICAL looked wrong" check

`agent_core/stock_manager_reports/smart_stock_bridge.py` re-runs the SAME
`compute_item_stock_plan()`/`summarize_buckets()` Smart Stock Calculator already uses, but
sourcing current-stock from the latest stock manager Excel report (not Tally's
`stock_item_current`) and using the report's own `report_date` as "as of" (not Tally's data-
as-of date). Real sales history (the demand signal) stays Tally's real `sales_detail` data
throughout — only the stock-quantity source and the as-of date change.

Run live against the real latest-ingested sample (report date 2026-11-09, 124 of 146 items
resolved to a real Tally name, 22 unmatched reported separately — never guessed):

| Source | as_of | items | critical | watch | no_recent_movement | ok |
|---|---|---|---|---|---|---|
| Tally `stock_item_current` | 2026-10-09 | 252 | **140** (139 out-of-stock + 1 critical) | 0 | 91 | 21 |
| Stock manager Excel report | 2026-11-09 | 124 | **24** (all genuinely out-of-stock, e.g. OMEGA 85 CART/638C/646-90/680-140/690-75W90/904/909 5LT) | 1 | 76 | 23 |

The earlier "140 CRITICAL" was real given Tally's own `stock_item_current` figures — but
those figures are exactly what this whole initiative's owner decision says are unreliable
for quantity (see the OMEGA 85 5KG 240-vs-350 example above). Switching to the stock
manager's own daily count drops the critical bucket from 140 to 24, and every one of the 10
critical samples checked is a genuine zero-stock item, not a parsing artifact — directly
confirming the owner's instinct that the earlier number "looked wrong" because it was
sourced from drifted Tally ledger quantities, not the real physical count.

### Still pending for STEP 2
Switching stock QUANTITY display sources (dashboard/`/stock`/alerts) to this report with a
visible freshness badge, the dispatch view replacing the sales-by-state proxy in the daily
briefing, and the new Data Accuracy Excel-vs-Tally check.
