# Daily Business Report — six consistency fixes, 13 Dec 2026

Owner review of the 13-Dec 7 PM report. Every figure in the report was
already right; what was wrong was that the report **contradicted itself**
— a headline that disagreed with the list under it, a heading that
disagreed with what it introduced, two number formats side by side, a
sentence pointing the wrong way, and one count built from a weaker rule
than the app's own.

No figure moved as a result of any of these fixes except the two that
were genuinely being computed wrongly (the critical-stock count and the
open-quotation count), and those moved to agree with lists already
printed in the same report.

---

## 1. "Today's 3 actions" over a list of 2

The PDF counted what it printed. **Both email bodies hard-coded three**
(`_email_body_text` and `_email_body_html` in
`fastapi_service/services/daily_report_service.py`) — the PDF's correct
logic lived inline where the email could not reach it.

One function now: `report_engine_v2.todays_actions_heading()`, with three
callers. A test asserts, by source inspection, that all three use it and
that none carries its own count.

The existing rule-test for this (`test_daily_report_readability_rules.py`)
re-implemented the f-string inline, which is exactly why it passed
through the bug — it was asserting about a copy, not about the shipped
code. It calls the real function now.

## 2. "1 Critical stock item" over 14 items needing action

`critical_count` counted only `status == "CRITICAL"` (1–3 days of cover)
and silently dropped every `OUT_OF_STOCK` item — so the headline read 1
while the Stock section listed 14, thirteen of them at **zero stock with
real demand in the last 90 days**.

The owner's rule — "0 stock + demand = critical" — is also this app's own
long-standing classification: `smart_stock_calculator.bucket_for_item()`
already folds `OUT_OF_STOCK` into `BUCKET_CRITICAL`, commenting "zero
stock is never merely a 'watch' item". This report was the one consumer
that disagreed with it.

`critical_count` is now identical **by construction** to
`action_items_total` — it is the length of the same list. The narrower
figure stays available as `low_cover_count`. The Stock tile's label went
from "Critical (≤ 3 days cover)" to "Critical (0 stock or ≤ 3 days
cover)" so the label matches the count.

The 2026-12-08 demand filter is untouched: a zero-stock item with no
movement in 90 days is still a count, not an action (127 of them today).

## 3. Western number grouping in two engine-composed strings

Every figure the PDF laid out itself was already Indian-grouped through
`pdf_report._inr()`. Two strings composed in the **engine** were not,
because they were built with a bare f-string:

| Was | Now |
|---|---|
| `Rs 444,208 overdue, 180-360 days.` | `Rs 4,44,208 overdue, 180-360 days.` |
| `Bill-wise pending Rs 12,105,264.51 …` | `Bill-wise pending Rs 1,21,05,264.51 …` |

Fixed at each source, not at each consumer:
`report_engine_v2._inr_text()` for the actions line, and
`bills_current._indian()` for the reconciling line and its `note` — the
latter applied once where the sentence is built, so the Outstanding page
and PermaBot get the same grouping rather than each re-formatting a
sentence they were handed.

Both email bodies already read every figure through `_inr()`, and are now
asserted clean of Western grouping too.

## 4. "the ageing buckets below" — printed above them, in four paragraphs

The Collections block emitted three separate paragraphs for one
relationship, the last of which pointed in the wrong direction. Now two
lines, composed in `reconcile_outstanding()` as `summary_lines` so the
email and the persisted record carry the same text:

> Headline Rs 1,19,04,747.67 is Tally's Balance Sheet ledger balance; the
> ageing buckets above are Tally's bill register and add to
> Rs 1,21,05,264.51.
>
> Difference Rs 2,00,516.84 = customer payments on account, not allocated
> to bills in Tally.

Shown to the paise deliberately: it is a reconciliation claim, and three
independently rounded rupee figures need not add up. The "DATA ERROR"
branch for buckets that do not tie to the register is unchanged.

## 5. "98 quotations awaiting follow-up" — really 9

The report read `quote_log.json` directly and treated a quotation as
pending unless the follow-up overlay held an explicit non-PENDING record
for it. That made **98 of the 111 quotations ever written** "awaiting
follow-up", topped by a Rs 1.02 Cr CPCL quotation from **15 July** — 151
days old and long past its own printed validity.

The app already had the right rule, in one place:
`followup_engine.build_followup_dashboard()`, the same function the
Quotation Follow-up page and Business Performance already use. The report
simply never called it. It does now, so the report and that page cannot
disagree.

### The rule, in full — what "open" means

1. **Not a duplicate re-issue** of the same (client, date) — the earliest
   of each group stays, the rest are excluded. *(1 today)*
2. **Not already awarded / lost / cancelled**, by either real signal —
   `status` on the quote_log record itself, read through the Portal's own
   `normalise_status()` (so "won" maps the same way here as on the Portal
   page), or an `offer_no` match in `data/awarded.json`, which is the
   quote_no of the quotation that won the order. *(3 today)*
3. **No human decision recorded** in the follow-up overlay — ACCEPTED,
   REJECTED, EXPIRED or CONVERTED all close it.
4. **AGE CUTOFF — 30 days from the quotation date.** This is
   `FollowUpConfig.default_validity_days`, which is the same 30 days every
   generated quotation's own terms print ("Prices are valid for 30
   days"). Past that it is expired, not pending. *(98 today — this is the
   cutoff that drops CPCL.)*

A record with **no** `status` field is **not** assumed closed (13 live
records have none): absence of evidence is not evidence of closure.

**Nothing was deleted.** Every one of the 111 quotations is still in
`quote_log.json`, and the report now states the rule under the count and
reports what was excluded rather than silently dropping it. The top-open
table gained "Quoted on" and "Days left" columns so "open" is checkable
instead of being taken on trust.

Side fix in the same place: the expiry sweep now skips awarded
quotations. It would otherwise stamp EXPIRED on a won order — a false
outcome, which is worse than no outcome.

## 6. Payables — one headline, one note

The Balance Sheet figure and the bill-register figure read as two
competing totals with no statement of which one leads. Now:

* **Headline tile** — "We owe (Sundry Creditors)" Rs 17,91,404, Tally's
  Balance Sheet group balance. Unchanged; it was already the tile.
* **One-line note** — "Bill-wise register: Rs 64,95,946.58 across 225
  bills from 55 suppliers. Difference = supplier payments on account, not
  allocated to bills in Tally."

Same shape as the receivables reconcile lines, and to the paise for the
same reason.

---

## Verification

**Report regenerated and emailed.** Through the live, restarted FastAPI
`/daily-report/send` — the same endpoint the 7 PM scheduler calls — to
`priyanshu@permaweld.com` only, `is_test=false`, recorded `SENT` in
`data/daily_reporting/delivery_log.json` at `2026-12-13T10:30:37Z`
(16:00 IST). **Three pages.** The 19:00 scheduled run will find this
delivery already recorded for 2026-12-13 and skip, so exactly one report
goes out today.

**App vs Tally** — `scripts/after_tally_restore.py --phase verify-app`,
read-only:

| Figure | Report | Tally | Match |
|---|---:|---:|:--:|
| Last voucher date | 2026-12-09 | 2026-12-09 | OK |
| Outstanding headline (Sundry Debtors) | 1,19,04,747.67 | 1,19,04,747.67 | OK |
| Outstanding bill-wise total | 1,21,05,264.51 | 1,21,05,264.51 | OK |
| Open bills | 96 | 96 | OK |
| Customers with outstanding | 55 | 55 | OK |
| Every customer, party by party | 55 of 55 | 55 | OK |
| Payables (Sundry Creditors) | 17,91,403.84 | 17,91,403.84 | OK |
| Sales Dec 2026 to date | 12,56,124.81 | 12,56,124.81 | OK |
| Stock value (physical groups) | 1,23,05,021.82 | 1,23,05,021.82 | OK |
| P&L net profit (FY to date) | 37,97,879.02 | 37,97,879.02 | OK |

**Stock value needs its own line.** The generic verify-app row compares
Tally's Stock Summary *grand* total, Rs 1,62,49,586.02, which includes
the `Services` group (Rs 39,44,564.20). The report excludes service items
by the owner's own standing requirement. Tally's seven physical groups —
Finalloy 3,65,600.00 + MAGNA 19,28,906.78 + OMEGA 59,77,364.54 + TLV Traps
29,85,766.37 + VALVES 8,96,856.30 + VELPLEX 59,940.00 + ZETA LUBE
90,587.83 — sum to **Rs 1,23,05,021.82**, the report's figure to the
paise.

**FY-to-date sales — every month re-verified today.** Tally's Sales
Register, month by month, against the same deduplicated voucher set the
report sums:

| Month | Report | Tally Sales Register | Match |
|---|---:|---:|:--:|
| Apr 2026 | 1,21,29,155.12 | 1,21,29,155.12 | OK |
| May 2026 | 1,66,59,870.89 | 1,66,59,870.89 | OK |
| Jun 2026 | 75,53,526.30 | 75,53,526.30 | OK |
| Jul 2026 | 88,02,406.69 | 88,02,406.69 | OK |
| Aug 2026 | 83,08,708.61 | 83,08,708.61 | OK |
| Sep 2026 | 1,29,50,024.51 | 1,29,50,024.51 | OK |
| Oct 2026 | 1,03,92,632.07 | 1,03,92,632.07 | OK |
| Nov 2026 | 83,39,136.02 | 83,39,136.02 | OK |
| Dec 2026 | 12,56,124.81 | 12,56,124.81 | OK |
| **FY to date** | **8,63,91,585.02** | **8,63,91,585.02** | OK |

April and June took two passes. Tally's single HTTP worker stopped
answering partway through the first one -- the wide FY range timed out
(`Read timed out (read timeout=15)`), and after a dozen consecutive
register slices every request failed, including the Balance Sheet call
that had succeeded minutes earlier. Read-only; nothing in Tally was
changed, and it recovered on its own within the hour. Re-read afterwards
as two requests ten seconds apart, which is the right way to pull
register figures on this machine: one pass, generous pauses, never retry
a timed-out range more than once.

**Tests.** 44 new hermetic tests in
`tests/test_daily_report_consistency_2026_12_13.py` (temp-dir stores,
fixture dicts, no Tally, no network, no writes to any real data file),
plus the two existing assertions that encoded the old behaviour, updated.
298 passed across the eleven related suites. PermaBot golden eval
**110/110**, and `tests/test_permabot_ask_anything.py` 55 passed.

Nine failures remain in `test_phase_v3_golden_eval.py`,
`test_phase31_tally_customer_history_linkage.py` and
`test_phase5_orchestration.py` — all confirmed pre-existing by re-running
them against a stashed working tree, and the first is the known
hardcoded-expectations set CLAUDE.md already documents.
