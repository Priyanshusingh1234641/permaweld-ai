# Runbook — after a TallyPrime backup is restored

**One command does all of it:**

```
.venv\Scripts\python.exe scripts\after_tally_restore.py
```

It runs the four phases below in order, writes
`reference/TALLY_RESTORE_RUN_<date>.md`, and exits non-zero if anything
is not clean. Everything else in this file is either (a) the manual
prerequisites the script cannot do for you, or (b) what to do when a
phase fails.

Read `reference/VERIFICATION_2026-12-09.md` alongside this — it is the
worked example this runbook was extracted from, and it names the eight
real bugs that pass found.

---

## 0. Before you run anything (manual — 2 minutes)

| Check | How | Why it matters |
|---|---|---|
| Company is open in Tally | Tally window | Nothing works otherwise. |
| `Client/Server` = **Both**, `ODBC` = Yes, Port **9000** | Tally → F1 → Advanced Config | The app talks XML over HTTP on 9000. |
| **Exactly one** company loaded | Tally → F1 → Shut Company lists what's open | An un-scoped report cannot be attributed to one company if two are open. |
| No modal dialog in the Tally window | look at it | **See "Tally stops answering" below — this is the single most likely way a run stalls.** |
| Nobody is mid-sync | `curl http://127.0.0.1:8000/tally/sync-status` | The script takes the shared sync lock, so it will simply wait, but knowing beats wondering. |

The script does **not** restart any service, and does not need to: it
calls the sync functions in its own process under the same cross-process
lock the schedulers use. If `server/src` or `next-app/` changed, that is
a separate concern — follow `CLAUDE.md`'s restart procedure for it.

---

## 1. `verify-tally` — the gate

```
.venv\Scripts\python.exe scripts\after_tally_restore.py --phase verify-tally
```

Checks, and **hard-stops the whole run** if any of them fail:

- port 9000 is listening **and** Tally's HTTP server actually answers;
- the company name Tally reports, asked three times — it transiently
  answers the literal `Unknown Company` on a freshly-started process
  (`TALLY_TRUTH_2026-12-09.md`), so one answer is not evidence;
- that name canonicalises to the configured default company
  (`TALLY_COMPANIES`' last entry). **This is the check that matters most
  after a restore.** A restore commonly renames the company in Tally's
  UI — the 2026-12-09 backup showed
  `Permaweld Private Limited 2026-27 (Schedule Backup)` on screen while
  Tally's *data interface* answered the clean
  `Permaweld Private Limited 2026-27`, so the suffix was a UI label only
  and `canonical_company_name()` was a no-op. If the wire name ever
  canonicalises to something else, records would be filed under a
  different `source_company` and the history splits in two;
- exactly one company is loaded;
- Tally's own last voucher date, per voucher type, from the **Voucher
  Register** — the one report family that genuinely honours a date range
  in TallyPrime EDU.

> **The last-voucher-date trap.** The last *Sales* voucher and the last
> voucher *overall* are different dates (2-Dec vs 7-Dec on 2026-12-09).
> The script takes the max across every voucher type, which is what the
> app's own `get_tally_data_as_of_date()` reports, so the two are
> comparable. A check that compares a sales-derived date against the
> overall one reports a false failure.

### Why it never issues its own "list companies" request

It parses every company name out of the **same un-stamped request
`get_company_name()` already makes**. On 2026-12-12 a separate
`TYPE>Company` collection request — specifically one with
`SVCURRENTCOMPANY` stamped on it — wedged Tally's single HTTP worker for
over half an hour. Do not add one back.

---

## 2. `sync` — the full catch-up

```
.venv\Scripts\python.exe scripts\after_tally_restore.py --phase sync
```

Legs, in this order, because each depends on the one before:

1. **Master data** (`run_master_sync`) — ledgers, groups, voucher types,
   stock item masters. First, because the bank/cash-ledger exclusion and
   the debtor/creditor bucket resolution both read `ledger_master`.
2. **Stock + outstanding snapshots** (`run_stock_and_outstanding_sync`)
   — writes the **snapshot manifests** that make "what is pending right
   now" exact. Without a manifest, an append-only store cannot tell a
   settled bill from an unchanged one (see
   `agent_core/tally_history/snapshot_manifest.py`).
3. **Full-FY vouchers, bills and balance-sheet totals** — `run_ingestion`
   + `run_detail_ingestion` with an **explicit `from_date`**, which
   deliberately bypasses the incremental sync cursor. After a restore the
   cursor describes the *previous* dataset; an incremental window would
   silently miss every voucher the restore changed before the cursor
   date. This is the long leg — **~27 minutes** measured on 2026-12-09.
4. **Altered/deleted voucher reconciliation** — see below.
5. **Cross-company overlap resolution** (`resolve_voucher_overlap`) —
   the same real voucher recorded under a previous company, resolved in
   favour of the current one.
6. **DuckDB rebuild** (`rebuild_analytics_store`) — the analytics store
   is derived; without this it keeps serving the pre-restore shape.

Then it asserts the app's last voucher date equals Tally's.

### Altered and deleted vouchers must not stay counted

This is the part a plain re-sync does **not** do, and it is specific to
a restore. `agent_core/tally_history/voucher_reconciliation.py`:

- **Altered.** A voucher's stable key includes `amount` and `party`, so
  an edited voucher hashes to a *new* key and the old record stays beside
  it — two states of one voucher, double-counted. Read-time dedup
  (`dedupe_cross_company_voucher_records`) collapses the pair for the
  consumers that call it, but the raw store, `count()`, and anything
  reading `list_all()` directly still see both.
- **Deleted.** A voucher removed in Tally just stops appearing. Nothing
  in an append-only store marks it gone, and there is no duplicate for
  read-time dedup to collapse — it lingers and is counted forever.

Both are settled by comparing the store against the **key set of a
full-window re-fetch**, and removing in-window, same-company records
Tally no longer returns. Four guards, each of which refuses the **whole**
removal rather than doing part of it:

| Guard | Behaviour |
|---|---|
| Another company's records | never touched — `company_merge` owns that decision |
| Outside the fetched window | out of scope; the fetch says nothing about them |
| An empty fetch | removes nothing (indistinguishable from a silent failure) |
| Over 50% of the window | refuses and says so — points at a bad window/company/fetch |

`--no-reconcile` skips the step; the stale records then **stay counted**,
which is only the right call if you are deliberately investigating them.
To look before you leap, `--dry-run` reports exactly what would go.

### If `keys.STABLE_FIELDS` ever changes again — migrate first

Guard 1 above only reaches current-company records, which made this step
nearly blind until `source_company` joined the voucher key on
2026-12-12 (Tally had 436 FY sales vouchers; only 132 stored records
carried the current company). If a key definition changes again:

```
python scripts/migrate_voucher_stable_keys.py --dry-run
python scripts/migrate_voucher_stable_keys.py --backup-dir <dir holding a copy of the store>
```

**Back up the store first** — the script refuses to run without a
backup directory and verifies the copy is byte-identical before touching
anything. Skipping the migration means the next ingestion appends a
second record for every voucher already stored. Afterwards, rebuild the
analytics store **and restart FastAPI**, which otherwise keeps computing
the old key from memory.

---

## 3. `verify-app` — app vs Tally

```
.venv\Scripts\python.exe scripts\after_tally_restore.py --phase verify-app
```

Produces the `Figure | App | Tally | Match` table: last voucher date,
outstanding headline, bill-wise total, open bills, **every customer**,
customer count, payables, sales (FY and month-to-date), stock closing
value, P&L net profit.

Three verdicts, deliberately distinct — a known gap is **never** folded
into a match:

- **✅ MATCH** — within 0.01%.
- **⚠ WITHIN_KNOWN_GAP** — within 1%, on a figure already established as
  an explained divergence (the 0.05% analytics-store-vs-Sales-Register
  gap, the 0.43% bill-wise-vs-ledger reconciling item). Not a pass; a
  "same as last time".
- **❌ MISMATCH** / **— UNAVAILABLE** — a missing figure is never
  silently compared against zero.

### Figures that are expected to differ, and why

| Figure | Expected state | Reason |
|---|---|---|
| Bill-wise pending vs Sundry Debtors | a few ₹ lakh apart | Unallocated on-account receipts/advances. **Not a fixed amount** — ₹59,860 on the 7-Dec dataset, ₹2,00,517 on the 9-Dec one. It moves as receipts are entered; judge it as a proportion (~0.4%), never against a remembered rupee figure. |
| App FY sales vs Tally Sales Register | **0.00% — they must tie exactly** | Was ~0.05% until 2026-12-12, when the last gap (₹42,480, one voucher) was traced and fixed. A gap here is now a real finding, not background noise — see `SALES_GAP_42480_ROOT_CAUSE.md`. |
| Tally's own three closing-stock figures | ₹1.64 Cr / ₹1.24 Cr / ₹1.10 Cr | Stock Summary all-groups / physical-only / Balance Sheet. **Tally disagrees with itself**; the Balance Sheet line reconciles to neither. Compare against the Stock Summary all-groups total. |
| Any historical "as on" figure | **untrustworthy** | See the EDU limitation below. |

### ⚠️ TallyPrime EDU silently falsifies historical "as on" dates

EDU honours `SVTODATE` **only when the day of month is 1, 2 or 31**. On
any other date it does not error — it silently returns the report as on
the **books-period end**, i.e. all data.

- **Current-state figures are fine.** "As on books end" ≡ "as on now",
  so outstanding, payables and stock are correct.
- **Every historical as-on query is wrong.** Month-end trends, ageing as
  of a past date, and period comparisons on non-1/2/31 dates are
  silently wrong with no error anywhere.
- **Voucher Registers are not affected** — verified date-correct, which
  is why the voucher sync and the last-voucher-date check are sound.

A licensed TallyPrime removes this entirely. Full evidence table in
`reference/TALLY_TRUTH_2026-12-09.md`.

---

## 4. `eval` — the golden eval must be 110/110

```
.venv\Scripts\python.exe scripts\after_tally_restore.py --phase eval
```

Equivalent to `python -m agent_core.analytics_store.eval_runner`. Owner
instruction (2026-12-06): **100% before reporting done.** Expected values
are computed at run time from the analytics store, so it does not go
stale after a sync.

If it drops, that is usually the eval doing its job. On 2026-12-09 it
fell to 107/110 and the cause was real: the re-ingestion had surfaced
cross-company duplicate vouchers (`v_sales_vouchers` held 435 rows for
428 distinct voucher numbers). Resolving the overlap restored 110/110.

Also run, by hand, when the data layer itself changed:

```
.venv\Scripts\python.exe -m pytest tests/test_permabot_ask_anything.py -q
```

`tests/test_phase_v3_golden_eval.py` is the older hardcoded set; its
remaining failures are known and pre-existing.

---

## Tally stops answering (port open, no reply)

The symptom: `curl http://localhost:9000/` hangs and returns nothing,
`tally.exe` is "Responding" with **low total CPU**, and the port is still
listening.

Low CPU is the tell. A stuck computation burns CPU; an idle process that
accepts TCP and never replies is **blocked on a modal dialog in the Tally
window**. TallyPrime's HTTP server is single-worker and a dialog stops it
dead.

1. **Look at the Tally window and dismiss any dialog** (Esc). This is
   almost always it.
2. If there is no dialog, wait — an abandoned heavy request keeps being
   processed after the HTTP client gives up (the client timeout does not
   cancel Tally's work).
3. Do not fire more requests at it. Concurrent requests against a
   single-worker server are how you make a healthy Tally look dead.

**Known triggers:** a `TYPE>Company` collection request, especially with
`SVCURRENTCOMPANY` stamped (2026-12-12 — wedged for 40+ minutes).

### A restarted Tally that still cannot be reached — check the PID that owns 9000

Restarting TallyPrime does **not** necessarily fix a wedged HTTP server,
and the UI will not tell you. Confirmed 2026-12-12: after a full
TallyPrime restart with the company reopened and the UI reporting
`Server is Running`, nothing could reach port 9000 — because a
**windowless `tally.exe` orphan from the previous session had never
exited and was still holding the port**, so the new instance silently
failed to bind it. "Server is Running" describes that instance's own
intent, not a reachable listener.

```powershell
Get-NetTCPConnection -LocalPort 9000 -State Listen | Select OwningProcess
Get-Process -Name tally | Select Id,StartTime,WorkingSet64,MainWindowTitle
```

The live instance is the one with a `MainWindowTitle` of `TallyPrime` and
a large working set (~200 MB). An orphan has **no window title** and sits
at ~15 MB. If the PID owning 9000 is not the live instance, kill the
orphan(s) — `taskkill /PID <pid> /F` — and then **re-arm the HTTP server
in the live instance** (F1 → Advanced Config, set `Client/Server` away
from `Both` and back, or close and reopen TallyPrime now that the port is
free). Freeing the port does not retroactively make the running instance
bind it.

Related but different: Tally intermittently answers the literal
`'Unknown Company'` on the first request of a freshly-started process
(reproduced twice on 2026-12-09, then 8/8 successes on immediate
re-probe). It is transient. The gate asks three times for exactly this
reason.

---

## When a phase fails

| Symptom | Cause / action |
|---|---|
| Phase 1: "Tally's HTTP server never answers" | Modal dialog — see above. |
| Phase 1: canonicalises to a different company | **Stop.** Do not sync. Either Tally has the wrong company open, or `TALLY_COMPANIES` in `.env` needs the restored name added. An `.env` edit is an owner decision. |
| Phase 1: "N companies are loaded" | Shut the extra company in Tally (F1 → Shut Company). |
| Phase 2: a leg reports `already_running` | A scheduled sync holds the shared lock. Re-run; it is not a failure. |
| Phase 2: `TIMED_OUT` | A leg exceeded 90 minutes. Check `logs/fastapi_task.log` and Tally's own state before re-running. |
| Phase 2: reconciliation refused | Read its `refused_reason`. A >50% removal means something is wrong upstream — do not raise the ceiling to make it pass. |
| Phase 3: app date ≠ Tally date | A voucher entity's fetch failed inside phase 2. Check `full_fy_ingestion.summary.by_entity` in the report for the entity with the error. |
| Phase 3: a customer appears app-only | A stale record the reconciliation did not reach (wrong company tag, or dated outside the window). |
| Phase 3: P&L `data_source` reads `heuristic_estimate` | **The figure is not real accounting data.** In Tally-only mode `calculate_pl()` tries Tally first and falls back to a labelled heuristic when Tally has no P&L for the period — which is also what happens when Tally is simply unreachable. Fix Tally, re-run. |
| Phase 3: FY sales short by a round amount | A specific voucher is missing, not a rounding artifact. Diff Tally's full register against the app on (date, voucher_no) — `get_sales_register(limit=None)`; the default 50-row cap makes this look impossible. Two causes seen: a `_KNOWN_CROSS_COMPANY_DUPLICATES` entry whose counterpart the restore removed, and a voucher frozen under an older `source_company`. Both documented in `SALES_GAP_42480_ROOT_CAUSE.md`. |
| Phase 2: ingestion `added` jumps into the thousands | Expected **once**, right after `source_company` joined the voucher key: every voucher Tally returns gets a fresh current-company record, and `resolve_voucher_overlap()` then removes the superseded old-company copies. Check raw-vs-deduped counts match and that analytics rows equal distinct (date\|vno\|type). If it repeats on a later run, the running FastAPI is still on the OLD key logic — restart it. |
| Phase 4: eval below 110/110 | Check for duplicate vouchers first — see above. |

## What this runbook deliberately does **not** do

- **Restart services.** The sync runs in the script's own process.
- **Edit `.env`.** Adding a company name to `TALLY_COMPANIES` is an
  owner decision, not an automated one.
- **Delete records tagged to a previous company.** 37 such records carry
  FY2026-27 dates that the current company's register does not return
  (`VERIFICATION_2026-12-09.md` 8.2). Deleting data because the *current*
  company file lacks it is a separate, reviewed decision.
- **Re-capture historical daily snapshots.** A snapshot taken against the
  pre-restore dataset cannot be verified retroactively (EDU will not give
  a historical as-on), and overwriting history to make a widget agree is
  the wrong fix.
- **Use a real user's login.** Read-only checks use the dedicated
  `test_qa` account per `CLAUDE.md`, left `active=false` afterwards.

## Tests

```
.venv\Scripts\python.exe -m pytest tests/test_after_tally_restore.py tests/test_voucher_reconciliation.py -q
```

Both are hermetic — no Tally, no network, no store, no writes. They
cover the comparison verdicts (including that the real ₹59,860 gap and
the 0.05% sales gap are **not** reported as matches), the identity gate
(including that the `(Schedule Backup)` suffix passes), the fiscal-date
arithmetic, and all four reconciliation guards.
