# Verification — 2026-12-09

Full-stack verification against live TallyPrime after the laptop restart
and the restored backup (`Permaweld Private Limited 2026-27 (Schedule
Backup)`, data to 7-Dec-2026).

Tally baseline: [`TALLY_TRUTH_2026-12-09.md`](TALLY_TRUTH_2026-12-09.md).
Screenshots: `reference/screenshots/verify_2026-12-09/` (52 pages).

**Headline:** Outstanding receivables — the reason for this pass — is
**fully reconciled, all 52 customers matching Tally exactly**. Eight
real bugs were found and fixed, including the ₹39.4 L stock gap (a
one-line sign error), a page that was **completely down** for the MD,
and payables overstated by 81%.

---

## 1. Services and access

| Service | Port | After reboot | Verified |
|---|---|---|---|
| FastAPI | 8000 | auto-started | `/docs` → 401 ✅ |
| Express | 4000 | auto-started | `/` → 404 ✅ |
| Next.js | 3000 | auto-started | `/login` → 200 ✅ |
| Tally ODBC | 9000 | running | ✅ |

No Scheduled Task failed to auto-start. `PermaweldFastAPI` and
`PermaweldExpress` both reported `Status: Running`;
`PermaweldHealthCheck` was `Ready`.

**Cloudflare quick tunnel:** `https://letters-orlando-colleagues-witness.trycloudflare.com`
— PID 9528, logged to `logs/cloudflared_quick.log`, detached, not
registered on startup. `/login` → 200.

**Restart procedure note.** FastAPI was restarted twice (to load the
parser and payables fixes). Both times `schtasks /end` reported
`SUCCESS` while the real `python.exe` kept port 8000 — exactly the trap
`CLAUDE.md` documents. Killing the **parent** PID with `/T /F` cleared
it both times. The health check was disabled for each window and
re-enabled after; every poll since reports `No state change since last
check`, so **no alert email was sent**.

Next.js was rebuilt and its `next start` process restarted (PID 18600)
— a rebuild alone does not take effect, per `CLAUDE.md`. Its parent was
already gone, confirming it runs as a detached orphan with no
supervision.

---

## 2. Tally connection and identity

| | |
|---|---|
| Tally UI shows | `Permaweld Private Limited 2026-27 (Schedule Backup)` |
| Tally's HTTP/ODBC layer reports | `Permaweld Private Limited 2026-27` |
| Companies loaded | exactly one ✅ |
| First / last voucher | 2026-04-01 / **2026-12-07** |
| Total vouchers FY2026-27 | 2,578 |

The `(Schedule Backup)` suffix is **a UI label only** — Tally's data
interface answers with the clean name, so `canonical_company_name()` is
a no-op and there is no split-history risk from this restore. No `.env`
change was needed or made.

---

## 3. Sync to 7-Dec — per-entity date verification

`app data as of` = **2026-12-07** = Tally's last voucher date ✅

| Entity | App max date | Tally max date | Match |
|---|---|---|:--:|
| sales | 2026-12-02 | 2026-12-02 | ✅ |
| purchase | 2026-11-27 | 2026-11-27 | ✅ |
| receipt | 2026-12-07 | 2026-12-07 | ✅ |
| payment | 2026-12-05 | 2026-12-05 | ✅ |
| journal | 2026-12-03 | 2026-12-03 | ✅ |
| contra | 2026-12-07 | 2026-12-07 | ✅ |

Two of these were wrong before this pass: journal read 2026-12-01 and
purchase 2026-11-26. Note the last **Sales** voucher is 2-Dec while the
last voucher overall is 7-Dec — a check comparing a sales-derived date
against 7-Dec will report a false failure.

Runs: incremental sync (598 s, OK, 0 errors), then a full-FY
re-ingestion with the fixed parser (1,627 s, OK, 5,490 fetched / 1,445
added / 4,045 duplicates, **0 errors**), then cross-company overlap
resolution (90 stale records removed), then a DuckDB rebuild.

---

## 4. Outstanding receivables — TOP PRIORITY, fully reconciled

| Figure | Screen | API | Tally | Match |
|---|---:|---:|---:|:--:|
| Headline (Sundry Debtors) | ₹1.39Cr | 13,887,990.71 | 13,887,990.71 | ✅ |
| Bill-wise pending | ₹1,39,47,851 | 13,947,851.11 | 13,947,851.11 | ✅ |
| Open bills | 91 | 91 | 91 | ✅ |
| Customers | 52 | 52 | 52 | ✅ |
| Ageing buckets sum | — | 13,947,851.11 | = bill-wise | ✅ |
| **Every customer, app vs Tally** | — | **52 of 52** | **52** | ✅ |

Zero mismatches, zero missing, zero extra parties.

**The reconciling line, shown on screen:**

> Bill-wise pending ₹1,39,47,851 − unadjusted on-account/advances
> ₹59,860 = Ledger balance ₹1,38,87,991 *(0.43%, not material)*

That ₹59,860.40 gap is **constant to the paisa across three independent
dates** (all-data, 2-Dec, 1-Dec), which is strong evidence it is a
single stable unallocated-advance item in Tally — not a parser bug, a
sign error, a period artifact or a double-count.

**What Accounts was seeing.** The store held ₹1,22,96,036.68 — 8 days
stale, because the 2026-12-08 sync ran against the pre-restore dataset
and the 10:00 IST refresh on 2026-12-09 failed **silently** (bug 1
below). Their complaint was real and is resolved.

### Payables

| Figure | API before | API after | Tally | Match |
|---|---:|---:|---:|:--:|
| Total Payables | 3,092,575.53 | **1,706,449.04** | 1,706,449.04 | ✅ |

Overstated by **₹13,86,126.49 (81%)** before this pass — see bug 6.

---

## 5. Page sweep — 52 md pages

Logged in as `test_qa` (role `md`), every page in the md sidebar opened
and screenshotted.

| Result | Count |
|---|---|
| Rendered correctly | 51 |
| **Completely broken** | **1 — `/pnl`** (fixed, bug 7) |
| HTTP 500 from an API | 1 — `/learning-intelligence` (fixed, bug 5) |
| HTTP 429 | 6 pages — **test artifact**, my sweep hit 52 pages in ~2 min and tripped the rate limiter. Not a product bug. |

**A correction worth recording:** my first automated pass reported "all
52 render, zero broken". That was wrong. The check measured
`textContent("body")`, which on Next.js returns the RSC script payload —
16,804 characters of JavaScript for a page displaying nothing but an
error. The screenshot caught what the automated check could not. Any
future sweep should assert on rendered `innerText`, not `textContent`.

### Key page figures

| Page | Figure | Screen | API | Tally | Match |
|---|---|---:|---:|---:|:--:|
| Dashboard | Outstanding | ₹1.39Cr | 13,887,990.71 | 13,887,990.71 | ✅ |
| Outstanding | Headline | ₹1.39Cr | 13,887,990.71 | 13,887,990.71 | ✅ |
| Outstanding | Bill-wise / bills | ₹1,39,47,851 / 91 | 13,947,851.11 / 91 | same | ✅ |
| Outstanding | Payables headline | ₹17,06,449 | 1,706,449.04 | 1,706,449.04 | ✅ |
| Stock | Stock value | ₹1.64Cr | 16,369,471.23 | 16,369,471.23 | ✅ |
| P&L | Net profit | ₹37.20L | 3,720,042.30 | Tally P&L | ✅ |
| P&L | Collection Rate | — | `null` | n/a in Tally-only mode | ✅ honest |
| Sales (analytics) | FY26-27 sales | — | 86,012,595 | 86,055,075.06 | ⚠ 0.05% |

---

## 6. PermaBot — 10 questions against Tally

All answered through the real `/ai/chat` endpoint as role `md`.

| # | Question | PermaBot | Tally | Match |
|---|---|---:|---:|:--:|
| 1 | Total outstanding receivables | 13,887,990.71 | 13,887,990.71 | ✅ |
| 2 | Open bills / bill-wise total | 91 / 13,947,851.11 | 91 / 13,947,851.11 | ✅ |
| 3 | Largest customer | APPGCL ₹18,31,926 | same | ✅ |
| 4 | Total owed to suppliers | 17,06,449 | 1,706,449.04 | ✅ |
| 5 | FY2026-27 sales | 86,012,595 | 86,055,075.06 | ⚠ 0.05% |
| 6 | Sales invoice count | 428 | 429 (register) / 430 (vouchers) | ⚠ −1/−2 |
| 7 | Most recent sales invoice | 2 Dec 2026 | 2026-12-02 | ✅ |
| 8 | Total closing stock value | 1,24,94,737 | 1,24,24,907 physical | ⚠ 0.56% |
| 9 | Stock items tracked | 290 | 290 | ✅ |
| 10 | Stock group by value | OMEGA ₹60,97,250 | 6,097,249.75 | ✅ |

Q10's other groups match Tally exactly — MAGNA, VALVES, Finalloy, ZETA
LUBE, VELPLEX all to the rupee; only TLV Traps is ₹69,831 over (the
same residual as Q8).

Every answer carried its source and a "how calculated" line, and
volunteered the reconciling line unprompted. Q4 correctly flagged that
Tally's two payables reports disagree.

---

## 7. Bugs found and fixed

| # | Commit | Bug | Impact |
|---|---|---|---|
| 1 | `1743b49` | Balance Sheet refresh reported `OK` after storing **zero** groups | Stale receivables **headline** persisted silently for 3 days |
| 2 | `ec3f119` | One busy moment on Tally cost a whole sync (2 paths) | A day's stock + outstanding snapshot skipped |
| 3 | `b37d9f2` | **Stock understated ₹78.9 L** — `abs(sum)` vs `sum(abs)` | **The ₹39.4 L daily-report gap** |
| 4 | `930fb05` | **68% of Journal vouchers dropped** for having no party | 535 of 785 journals missing |
| 5 | `d9578c0` | Customer-360 HTTP 500 — NaN is truthy | `/learning-intelligence` broken |
| 6 | `0d1011b` | **Payables 81% overstated** — wrong source | MD saw ₹30.9 L vs Tally's ₹17.1 L |
| 7 | `b466baa` | **P&L page completely down** — `.toFixed()` on null | Entire page unreadable |
| 8 | (in 2) | Test reached live Tally and depended on the silent `OK` | `test_phase27` 2 failed → 1 failed |

### 3 — the ₹39.4 L stock gap

`get_stock_summary_total_value()` computed `abs(sum(signed_amounts))`.
Seven of eight stock groups come back negative; **"Services" comes back
positive (₹39,44,564.20)**, so it was *subtracted* instead of added:

```
abs(sum(...)) =   84,80,342.83   reported
sum(abs(...)) = 1,63,69,471.23   correct
error         =   78,89,128.40   = 2 x Services
```

Corroborated three ways: the corrected total equals the exploded
report's own item-level total to the paisa, the StockItem object field
agrees item-for-item, and a live re-run returns 1,63,69,471.23.

**What this was NOT.** The StockItem `$ClosingValue` field — documented
in `utils/tally_connector.py` as DISPROVEN on 2026-12-02 — was the
obvious suspect and is innocent here: on this dataset it agrees exactly
with the live report, item for item, including the OMEGA items from that
original investigation. I had diagnosed it as the cause and was wrong;
live testing before changing any sync code caught it.

### 7 — the P&L page

```
TypeError: Cannot read properties of null (reading 'toFixed')
```

In Tally-only mode the backend returns `collection_pct: null` on purpose.
The throw happened during render, so React unmounted the whole route:
every other figure on the page was correct and none were visible.
Nothing guarded it because `PlData` declared `collection_pct: number` —
the **type asserted a guarantee the API never made**. Eleven such fields
are now `number | null`.

---

## 8. Remaining gaps, with exact reasons

### 8.1 TallyPrime Educational mode silently falsifies historical dates

**Not fixed — a Tally licensing limit, not an app bug.** EDU honours
`SVTODATE` only on day **1, 2 or 31**; any other date silently returns
the report as on the **books-period end** rather than erroring.

- **Current-state figures are unaffected** — all vouchers end 7-Dec, so
  "books end" ≡ "now". Outstanding, payables and stock are correct.
- **Every historical "as on" query is wrong.** Every 30-day month-end
  (Apr/Jun/Sep/Nov) silently returns today's figure. Month-end trends,
  ageing as of a past date, and period comparisons on non-1/2/31 dates
  cannot be trusted.
- Voucher Registers are **not** affected — verified date-correct.

A licensed TallyPrime removes this entirely. On EDU the honest fix is to
clamp every "as on" request to the nearest honoured date, label it on
screen, and make a refused date an error rather than a silent fallback.
**Not implemented — it needs your decision on licensing first.**

### 8.2 Voucher counts: residual differences after dedup

| Entity | App (deduped) | Tally | Delta |
|---|---:|---:|---:|
| sales | 428 | 430 | **−2** |
| purchase | 34 | 34 | 0 ✅ |
| receipt | 412 | 404 | +8 |
| payment | 848 | 836 | +12 |
| journal | 789 | 785 | +4 |
| contra | 71 | 71 | 0 ✅ |

90 stale cross-company duplicates were removed via
`company_merge.resolve_voucher_overlap()` (59 summary + 31 detail). The
pre-restore copies carried **different amounts** for the same voucher
numbers (e.g. SPARK AUTOMATION ₹7,04,565 → ₹8,31,387) and old party
names — genuine "altered in Tally" cases, now resolved in favour of the
current company.

What remains is **37 records tagged to the previous company
(`Permaweld Private Limited 2025-2026`) carrying FY2026-27 dates**, which
Tally's current register does not return. `resolve_voucher_overlap()`
deliberately leaves these alone — there is no current-company
counterpart to prefer, and deleting data merely because the current
company file lacks it is not a call to make automatically.

**Recommended:** filter voucher reporting by the configured
company-period ownership (2026-27 owns 2026-04-01 onward), which is a
reporting-layer change, not a deletion. **Not done** — it touches many
consumers and warrants its own reviewed change.

The sales **−2** is separate: `dedupe_cross_company_voucher_records()`
collapses two genuinely distinct Tally vouchers that share its natural
key. Small, but it means sales counts read 428 where Tally says 430.

### 8.3 Three Tally figures for closing stock

All at the same effective date, all from Tally:

| Source | Value |
|---|---:|
| Stock Summary, all groups (corrected) | 1,63,69,471.23 |
| Stock Summary, physical only (excl. Services) | 1,24,24,907.03 |
| Balance Sheet → `Closing Stock` | 1,09,90,460.93 |

The first two are internally consistent and differ only by the Services
group. **Tally's Balance Sheet line is a third figure that reconciles to
neither** (₹14,34,446 below physical-only). This is Tally disagreeing
with itself; it is not caused by the app and is not fixed here.

### 8.4 Day-over-day comparison shows "NO CHANGE" on a stale snapshot

The Outstanding page's comparison reads ₹1,22,96,036.68 for both
2026-12-08 and 2026-12-09 and reports `NO_CHANGE`, while the headline
correctly reads ₹1,38,87,990.71.

Cause: a **downstream consequence of bug 1**. The daily snapshots for
7, 8 and 9 Dec all froze on the same value because the Balance Sheet
store never refreshed; today's was captured at 02:37 UTC, before the
sync. **Not re-captured** — the 7th and 8th were taken against the
pre-restore dataset and cannot be verified retroactively (EDU will not
give a historical as-on for those dates), and overwriting history to
make a widget agree is the wrong fix. Tomorrow's scheduled capture will
record the correct figure, after which the comparison becomes meaningful
again.

The cached Morning Briefing shows the same stale ₹1,22,96,037 for the
same reason and will refresh on its next generation.

### 8.5 Four different "sales revenue" figures

| Source | FY2026-27 revenue |
|---|---:|
| Tally Sales Register (`total_revenue`) | 8,60,55,075.06 |
| App analytics store (`v_sales_vouchers`) | 8,60,12,595 |
| Tally P&L / app P&L page | 7,10,55,884.02 |
| `/api/sales/overview` (legacy register path) | 6,31,46,511.42 |

The analytics-store figure tracks Tally's Sales Register to **0.05%** —
that path is sound. The P&L figure is a different measure (Tally's own
P&L revenue, net of GST). **`/api/sales/overview` is the outlier at
−27%** and still reads the legacy source rather than the Tally-backed
one. Not investigated further in this pass; flagged for the accountant
to define which measure is "revenue" before anything is changed.

### 8.6 Pre-existing test failures (not introduced here)

- `tests/test_phase27_tally_ingestion.py::test_a_failed_entity_fetch_does_not_erase_previously_ingested_history`
  — order-dependent; fails identically on the session-start baseline
  `53e631e` when run in isolation.
- `tests/test_phase31_tally_customer_history_linkage.py::test_outstanding_record_becomes_an_outstanding_observation_event`
  — `COMPANY_MISMATCH`; verified failing on `53e631e` too.

Both were confirmed pre-existing by checking out the baseline and
re-running.

### 8.7 Uncommitted work from a previous session

`agent_core/stock_intelligence/` (3 files),
`tests/test_phase25_dataset_quality.py`, `reference/STATUS_2026-12-03.md`
were already modified when this session began (their comments date them
to 2026-12-01). **Left untouched and excluded from every commit here.**

---

## 9. Test and eval status

| Suite | Result |
|---|---|
| PermaBot golden eval | **110/110** ✅ (en=73, hi=10, hinglish=27) |
| `tests/test_permabot_ask_anything.py` | 55 passed, 155 subtests ✅ |
| `tests/test_balance_sheet_totals_sync.py` | 7 passed ✅ (new) |
| `tests/test_tally_transient_failure_retry.py` | 11 passed ✅ (new) |
| `tests/test_stock_summary_total_sign.py` | 9 passed ✅ (new) |
| `tests/test_voucher_party_optional.py` | 9 passed ✅ (new) |
| `tests/test_timeline_nan_json_safety.py` | 11 passed ✅ (new) |
| `tests/test_outstanding_intelligence_payables.py` | 9 passed ✅ (rewritten) |
| `tests/test_outstanding_headline_source.py` | 53 passed ✅ |
| `next-app` typecheck | clean ✅ |

The golden eval briefly dropped to 107/110 mid-pass. That was the eval
doing its job: it caught the cross-company duplicate vouchers the
re-ingestion surfaced (`v_sales_vouchers` had 435 rows for 428 distinct
voucher numbers). Resolving the overlap in the `*_detail` entities
restored 110/110.

---

## 10. Test account

`test_qa` (role `md`, the account `CLAUDE.md` designates for this) was
used — not a new `test_qa_md`, and never a real user's credentials. It
has no `people` entries, so no OTP was involved and no real person's
email was touched. Password set to a 32-character random value that was
never printed or logged, rotated again afterwards, and the account
returned to `active=false`. Both toggles are audited under
`system (Priyanshu)`.
