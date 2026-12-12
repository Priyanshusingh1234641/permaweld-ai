# Verification — 2026-12-12

Catch-up sync and re-verification after a **new** TallyPrime backup was
restored (data to **9-Dec-2026**, two days newer than the 7-Dec dataset
`VERIFICATION_2026-12-09.md` covers).

Run entirely through the new `scripts/after_tally_restore.py`, which this
pass also produced — so this document is both the result and the first
real exercise of that script.

**Headline:** every compared figure matches Tally, **all 55 customers
exactly**, golden eval 110/110. No service was restarted, no `.env`
edited, no real user's login used. The one non-match is the known 0.049%
analytics-store-vs-Sales-Register gap.

---

## 1. Tally verification (phase 1 — the gate)

| Check | Result |
|---|---|
| Port 9000 | open, HTTP 200, owned by PID 5972 |
| Company name, asked ×3 | `Permaweld Private Limited 2026-27` — identical each time |
| Canonical identity | `Permaweld Private Limited 2026-27` = configured default ✅ |
| Companies loaded | **exactly one** ✅ |
| **Tally last voucher date** | **2026-12-09** |

**No `(Schedule Backup)` suffix this time.** The 9-Dec restore showed
that suffix in Tally's UI; this one reports the clean name on the wire
too, so `canonical_company_name()` is again a no-op. Records land under
the same `source_company` they always have — no split-history risk, and
no `.env` change was needed or made.

### Per-type last voucher date

| Entity | Tally |
|---|---|
| sales | **2026-12-09** |
| journal | **2026-12-09** |
| contra | 2026-12-08 |
| receipt | 2026-12-07 |
| payment | 2026-12-07 |
| purchase | 2026-11-27 |
| sales_return | 2026-09-04 |
| purchase_return | 2026-07-17 |

Unlike the 7-Dec dataset (where Sales ended 2-Dec while the overall last
voucher was 7-Dec), here Sales **is** one of the newest types. The
comparison still uses the max across all types on both sides, which is
what `get_tally_data_as_of_date()` reports.

---

## 2. Catch-up sync

Today's 10:30/10:35/10:45 scheduled syncs all ran **before** this
restore, so a full-FY catch-up was run rather than an incremental one —
an explicit `from_date` deliberately bypasses the sync cursor, which
after a restore still describes the *previous* dataset.

| Leg | Status | Fetched | Added | Duplicates |
|---|---|---:|---:|---:|
| Master data | OK | 5,644 | 5,643 | 1 |
| Stock + outstanding snapshots (with manifests) | OK | 3,323 | 3,322 | 1 |
| Full-FY vouchers/bills/balance-sheet — summary | OK | 2,938 | 87 | 2,851 |
| Full-FY — line-item detail | OK | 2,615 | 57 | 2,558 |
| DuckDB rebuild | OK | — | — | — |

Zero errors on every leg. The full-FY ingestion took **~19 minutes**
(vs ~27 on 2026-12-09).

**App last voucher date = 2026-12-09 = Tally's.** ✅

### Altered and deleted vouchers — 34 stale records removed

New this pass: `agent_core/tally_history/voucher_reconciliation.py`.
A restored backup breaks the append-only store's core assumption in two
ways that no previous step handled — an **altered** voucher hashes to a
new stable key and the old record lingers beside it (double-counted in
the raw store), and a **deleted** voucher simply stops appearing with
nothing ever marking it gone. Both are settled against the key set of a
full-window re-fetch.

| Entity | Removed | In-window (current co.) | Tally keys | Other-company (skipped) | Refused |
|---|---:|---:|---:|---:|---|
| journal | **18** | 707 | 799 | 1,183 | — |
| payment | **12** | 394 | 847 | 3,121 | — |
| receipt | **3** | 134 | 407 | 1,540 | — |
| sales | **1** | 132 | 436 | 1,548 | — |
| purchase | 0 | 23 | 34 | 88 | — |
| contra | 0 | 49 | 74 | 145 | — |
| sales_return | 0 | 6 | 9 | 26 | — |
| purchase_return | 0 | 1 | 1 | 1 | — |
| **Total** | **34** | | | | **no refusals** |

No guard fired — every removal was a small fraction of its window, and
no fetch came back empty.

Cross-company overlap resolution then removed **2** further records
(1 `sales`, 1 `journal_detail`).

### ⚠️ A real limitation this exposed, not fixed here

Look at the "other-company (skipped)" column: for `sales`, Tally returns
**436** vouchers for the FY, but only **132** stored records are tagged
to the current company. The rest carry a *previous* company's
`source_company`.

The cause is structural: a voucher's stable key does **not** include
`source_company` (only `outstanding`/`payable` had it added — see
`keys.py`'s own comment on that fix). So a voucher already stored under
an older company hashes identically on re-ingestion and
`append_records()` skips it as a duplicate **without re-tagging it**.
That is why the full-FY pass added only 87 summary records against 2,851
duplicates.

Consequences, stated plainly:

- **The reported figures are unaffected.** Read-time dedup
  (`dedupe_cross_company_voucher_records`) groups by date + voucher_no +
  vch_type and prefers the current company, so totals tie to Tally —
  confirmed by every row in section 3.
- **Reconciliation coverage is narrower than it looks.** Guard 1 skips
  other-company records by design (deleting data because the *current*
  company file lacks it is a separate, reviewed decision — the same
  reasoning `company_merge` applies). So an altered or deleted voucher
  that happens to be tagged to an older company is **not** caught. The
  34 removals above are the current-company subset only.

**Recommended, not done:** add `source_company` to the voucher stable
key, exactly as was done for bills, so re-ingestion re-tags a
carried-forward voucher to the current company and dedup collapses the
pair. It touches every voucher entity and its consumers, so it warrants
its own reviewed change rather than being slipped into a restore pass.

---

## 3. App vs Tally

| Figure | App | Tally | Match |
|---|---:|---:|:--:|
| Last voucher date | 2026-12-09 | 2026-12-09 | ✅ |
| Outstanding headline (Sundry Debtors) | 11,904,747.67 | 11,904,747.67 | ✅ |
| Outstanding bill-wise total | 12,105,264.51 | 12,105,264.51 | ✅ |
| Open bills | 96 | 96 | ✅ |
| Customers with outstanding | 55 | 55 | ✅ |
| **Every customer, app vs Tally** | **55 of 55** | 55 | ✅ |
| Total payables (Sundry Creditors) | 1,791,403.84 | 1,791,403.84 | ✅ |
| Sales FY 2026-27 | 86,349,105.02 | 86,391,585.02 | ⚠ 0.049% |
| Sales Dec 2026 (to date) | 1,256,124.81 | 1,256,124.81 | ✅ |
| Stock closing value (all groups) | 16,249,586.02 | 16,249,586.02 | ✅ |
| P&L net profit | 3,797,879.02 | 3,797,879.02 | ✅ |

**Zero mismatches, zero missing customers, zero extra customers.** The
only non-match is the long-standing 0.049% gap between the analytics
store's `v_sales_vouchers` and Tally's own Sales Register — reported as a
distinct `WITHIN_KNOWN_GAP` verdict, deliberately never folded into
"match".

### Movement against the 7-Dec dataset

| Figure | 7-Dec dataset | 9-Dec dataset | Change |
|---|---:|---:|---:|
| Sundry Debtors | 13,887,990.71 | 11,904,747.67 | −1,983,243.04 |
| Bill-wise pending | 13,947,851.11 | 12,105,264.51 | −1,842,586.60 |
| Open bills | 91 | 96 | +5 |
| Customers | 52 | 55 | +3 |
| Payables | 1,706,449.04 | 1,791,403.84 | +84,954.80 |
| Stock (all groups) | 16,369,471.23 | 16,249,586.02 | −119,885.21 |
| P&L net profit | 3,720,042.30 | 3,797,879.02 | +77,836.72 |

Receivables fell ~₹19.8 L while the bill count rose — consistent with
real collections against older bills plus new invoicing, over the two
extra days this backup carries.

### ⚠️ The bill-wise-vs-ledger gap is NOT constant

`VERIFICATION_2026-12-09.md` recorded the gap as **₹59,860.40,
"constant to the paisa across three independent dates"**, and used that
constancy as evidence of a single stable unallocated-advance item.

On this dataset the gap is **₹200,516.84** (12,105,264.51 −
11,904,747.67) — 0.42% of the headline, a similar *proportion* but
3.35× the rupee amount.

So the constancy observed on 9-Dec held **across three as-on dates
within one dataset**, not across datasets. The gap is a real, moving
reconciling item — most likely unallocated on-account receipts, which
genuinely change as receipts are entered — and **not** the single fixed
line the earlier wording implies. It remains immaterial as a proportion
and still wants the accountant's confirmation of its cause; the
"constant to the paisa" framing should not be relied on.

### P&L is not an independent confirmation

In Tally-only mode the app's P&L **is** a live Tally read
(`smart_accounts._real_pl_from_tally()`), so agreement here is
near-tautological. The row's real job is catching a silent fallback: when
Tally is unreachable, `calculate_pl()` drops to a labelled heuristic
estimate and `data_source` reads `heuristic_estimate`. It read `tally`
on this run — observed live earlier today reading `heuristic_estimate`
with a fabricated-looking −₹1,80,000 while Tally was down, which is
exactly the failure the check exists for.

---

## 4. Tests and eval

| Suite | Result |
|---|---|
| PermaBot golden eval | **110/110** ✅ (en=73, hi=10, hinglish=27) |
| `tests/test_permabot_ask_anything.py` | 55 passed, 155 subtests ✅ |
| `tests/test_voucher_reconciliation.py` | 21 passed ✅ (new) |
| `tests/test_after_tally_restore.py` | 44 passed ✅ (new) |

The eval did **not** dip this time. On 2026-12-09 it fell to 107/110
because re-ingestion surfaced cross-company duplicate vouchers
(`v_sales_vouchers` held 435 rows for 428 distinct voucher numbers).
Checked explicitly here: `sales` holds **1,677 rows for 1,677 distinct
voucher numbers** — no duplication, which is why it stayed at 110/110.

---

## 5. Tally was unreachable for ~5 hours — my fault, and how

Worth recording because both failure modes are easy to hit again and
neither is obvious from Tally's UI.

**1. A `TYPE>Company` collection request wedged Tally's single HTTP
worker.** Probing "how many companies are loaded" via
`_fetch_collection_rows("Company", ...)` — which stamps
`SVCURRENTCOMPANY` — made Tally stop answering entirely: TCP accepted,
no HTTP reply, for 40+ minutes. `tally.exe` reported "Responding" with
only ~8 CPU-seconds total, i.e. **idle, not computing**.

> **Low CPU + open port + no reply = blocked on a modal dialog in the
> Tally window, not a stuck computation.** A stuck TDL evaluation burns
> CPU; an idle process that accepts TCP and never replies is waiting on
> someone to press Esc.

`scripts/after_tally_restore.py` now parses every company name out of
the **same un-stamped request `get_company_name()` already makes**, and
never issues a Company-collection request of its own.

**2. A TallyPrime restart left an orphan squatting port 9000.** After a
full restart with the company reopened and the UI reporting
`Server is Running`, nothing could reach 9000 — two **windowless
`tally.exe` processes from the previous session had never exited**, and
one of them still owned the port, so the new instance silently failed to
bind it. "Server is Running" describes that instance's own intent, not a
reachable listener.

Identify with `Get-Process -Name tally | Select Id,StartTime,WorkingSet64,MainWindowTitle`
— the live instance has `MainWindowTitle` = `TallyPrime` and ~200 MB; an
orphan has no window title and ~15 MB. Killing the orphans freed the
port but did **not** retroactively make the running instance bind it;
the HTTP server had to be re-armed.

Both are now in `reference/TALLY_RESTORE_RUNBOOK.md`'s troubleshooting
section. No Tally data or configuration was changed at any point — the
only Tally-side action was terminating two orphaned processes, with the
owner's explicit approval.

---

## 6. One script bug, found by running it

`--phase verify-app` standalone had no phase-1 result to take Tally's
last voucher date from, so that row read `UNAVAILABLE` and dragged the
whole table's verdict to `UNAVAILABLE` even though every other figure
matched. Fixed: the phase now measures the date itself when it was not
handed in, so it is self-contained. Re-run exits 0.

---

## 7. Test account

**None was used.** Every figure in section 3 comes from the same
functions the API endpoints call, read in-process and read-only — no
login, no token, no HTTP auth surface touched. `test_qa` was never
activated and remains `active=false`; no `test_qa_md` account was
created. Nothing was emailed.

---

## 8. Uncommitted work left untouched

`agent_core/stock_intelligence/` (3 files),
`tests/test_phase25_dataset_quality.py` and
`reference/STATUS_2026-12-03.md` were already modified when this session
began — the same pre-existing changes `VERIFICATION_2026-12-09.md` 8.7
records. **Left untouched and excluded from every commit here.**
