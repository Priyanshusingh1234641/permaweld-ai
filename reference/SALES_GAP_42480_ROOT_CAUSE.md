# The ₹42,480 FY2026-27 sales gap — root cause and fix

**Date:** 2026-12-12. **Status:** fixed; FY sales now ties to Tally exactly.

| | App | Tally | |
|---|---:|---:|---|
| Before | 86,349,105.02 | 86,391,585.02 | −42,480.00 |
| After | **86,391,585.02** | **86,391,585.02** | **0.00** ✅ |

Invoice count also now ties: **436 = 436**.

---

## The missing voucher

| Field | Value |
|---|---|
| Voucher no | **`PMB/26-27/CM-012`** |
| Date | **2026-05-05** |
| Party | **`MEDREICH  LTD.`** (two spaces, as Tally spells it) |
| Amount | **₹42,480.00** |
| Voucher type | Sales (Credit Note series) |
| Ledger lines | `MEDREICH  LTD.` −42,480.00 (ISPARTYLEDGER=Yes), `SGST PAYABLE` 3,240.00, `CGST PAYABLE` 3,240.00 |
| Inventory | `Thermography Survey` 36,000.00 |
| `ISCANCELLED` / `ISOPTIONAL` | No / No |

Found by diffing Tally's full FY Sales Register (436 rows, `limit=None`)
against the app's `sales` table on (date, voucher_no): exactly **one**
voucher present in Tally and absent from the app, for exactly ₹42,480.00.

## The 8-Dec explanation was wrong

The gap was attributed to data "after the sync cutoff". That was never
possible: the voucher is dated **5-May-2026**, seven months before any
cutoff under discussion. The figure was equally short on 8-Dec and on
12-Dec because the cause had nothing to do with recency.

It was also not the parser. Fetching the raw Voucher Register XML for
1–10 May and running `_parse_vouchers()` on it returns the voucher
correctly, with `amount=42480.0` — the `amount == 0` drop condition
(which does legitimately drop one Sales voucher per the parser's own
notes) is **not** what removed this one.

## Root cause — two bugs interacting

### 1. A hardcoded dedup entry deleted the last surviving copy

`cross_company_dedup._KNOWN_CROSS_COMPANY_DUPLICATES` has contained,
since 2026-12-05:

```
("Permaweld Private Limited 2025-2026", "2026-05-05", "PMB/26-27/CM-012")
```

That was **correct when added**. The store then held *two* copies of the
voucher — 2025-2026 @ 2026-05-05 and 2026-27 @ 2026-07-31 — and the entry
said "prefer the 2026-27 copy".

The 9-Dec Tally restore does not contain the 2026-27 @ 2026-07-31 copy.
Tally's register now has this voucher only at 2026-05-05. So the entry
was deleting **the only record of a real voucher**, with no counterpart
left to prefer.

Proven by tracing the dedup tiers over the live store:

| Stage | CM-012 @ 2026-05-05 present |
|---|---|
| raw store | 1 — `('…2025-2026', 42480.0)` |
| after Tier 1 (exact date) | 1 |
| after Tier 2 (near date) | 1 |
| **after Tier 3 (known list)** | **0** |

A bare "delete this record" rule is only ever correct while its
counterpart exists, and nothing checked that.

### 2. The voucher stable key omitted `source_company`

Why wasn't there a current-company copy for Tier 3 to prefer? Because
re-ingestion could not create one. The voucher's stable key hashed
**identically** under all three companies:

```
Permaweld Private Limited 2026-27        -> 3cbf871984cdf821…
Permaweld Private Limited 2025-2026      -> 3cbf871984cdf821…
Permaweld Private Limited (from 1-Apr-24)-> 3cbf871984cdf821…
```

So `append_records()` saw the key already present (under 2025-2026) and
skipped it as a duplicate **without re-tagging it**. This is the exact
bug already fixed for bills on 2026-12-05 by adding `source_company` to
the `outstanding`/`payable` keys — vouchers never got the same fix.

Its scale, measured live: Tally returned **436** FY2026-27 sales
vouchers while only **132** stored records carried the current company.
A full-FY pass added 87 records against 2,851 "duplicates".

## The fixes

### Fix 1 — Tier 3 now names, and checks for, its counterpart

`_KNOWN_CROSS_COMPANY_DUPLICATES` changed from a set of "delete this"
keys to a mapping that names the counterpart each entry defers to:

```python
(source_company, date, voucher_no) -> (counterpart_company, counterpart_voucher_no)
```

A listed record is dropped **only when that named counterpart actually
survives** in the data. Each entry's comment already stated its
counterpart in prose; this makes it data the code can verify.

**A structural counterpart test was tried first and does not work.**
These four entries exist precisely *because* their two copies disagree,
and they disagree on a different dimension each time — `"172"` vs
`"PSI013017144"` is a different voucher number entirely, `"117571"`
differs in party and amount, `"2026-27/JV/142"` in date and amount.
Requiring the same voucher number broke the `"172"` entry and let that
duplicate back in; `tests/test_cross_company_dedup.py` caught it
immediately, and there is now a regression test for the
differently-numbered case specifically.

### Fix 2 — `source_company` added to the voucher stable key

`keys._VOUCHER_STABLE_FIELDS` is now
`(date, voucher_no, party, vch_type, amount, source_company)`, covering
all eight summary voucher entity types.

**`*_detail` types are deliberately excluded.**
`business_unit_classification` and `gst_detail` reference detail records
by `source_stable_key` — 2,569 such references in the live store.
Rekeying detail would orphan every one. Verified first that **no**
derived record references a summary voucher key, which is what makes the
change safe where it was applied.

No call site needed changing: `ingestion._ingest_batch`,
`master_sync._ingest_master_batch`,
`voucher_detail_ingestion._ingest_detail_batch` and the restore script's
reconciliation all already stamp `source_company` **before** computing
the key. That ordering is now load-bearing and is documented as such.

### Migration — 9,063 records re-filed

`scripts/migrate_voucher_stable_keys.py`. Without it the next ingestion
would compute the new key, not find it, and append a **second** record
for every voucher already stored — doubling sales, receipts, payments and
journals.

- Refuses to run without a `--backup-dir` containing a copy of the store,
  and verifies that copy is **byte-identical** before changing anything
  (a stale backup is worse than none).
- `--dry-run` reports the full plan and writes nothing.
- Only each record's key changes; `data`, `ingested_at`, `source` and
  `schema_version` are carried over untouched.
- Asserts record counts are unchanged afterwards — a rekey moves
  records, it never adds or drops one.

Result: **9,063 rekeyed, 0 unchanged, 0 collisions**, per-entity counts
identical before and after. Backup at
`data/tally_history/backups/pre_voucher_rekey_2026-12-12/`
(sha256 `489bb94c7e2c87e2…`).

Adding a field to a key only makes it more specific, so two distinct old
keys cannot collide into one new key. The method still counts and reports
collisions rather than silently overwriting, and keeps the first record.

## No double counting — verified

Re-tagging deliberately creates a second record for a voucher already
held under an older company. That must not inflate anything:

| Entity | Raw store | After read-time dedup | Analytics rows vs distinct (date\|vno\|type) |
|---|---:|---:|---|
| sales | 1,678 | 1,678 | 1,678 / 1,678 ✅ |
| receipt | 1,671 | 1,667 | 1,667 / 1,667 ✅ |
| payment | 3,503 | 3,501 | 3,501 / 3,501 ✅ |
| journal | 1,872 | 1,868 | 1,868 / 1,868 ✅ |
| purchase | 111 | 108 | 108 / 108 ✅ |

The re-run's own arithmetic shows the mechanism working as designed:
ingestion **added 305** current-company sales records (the re-tagging),
then `resolve_voucher_overlap()` **removed the 305** superseded
old-company copies — net zero, and the current company now holds exactly
**436** FY sales records, matching Tally's 436 to the row.

Current-company coverage after the fix:

| Entity | Current-company records before | After | Tally |
|---|---:|---:|---:|
| sales | 132 | **436** | 436 |
| receipt | 134 | **407** | 407 |
| payment | 394 | **847** | 847 |
| journal | 707 | **799** | 799 |

Reconciliation consequently removed **0** stale records on the re-run
(its in-window set now equals Tally's fetched key set exactly) — the 34
it removed on the previous pass are already gone.

## Tests

`tests/test_voucher_source_company_key.py` — 21 tests, hermetic (temp-dir
store, no Tally, no network, no writes to real data):

- all eight summary voucher types key on `source_company`; the three
  companies now produce three distinct digests;
- `*_detail` and bills assertions, so the deliberate exclusion cannot be
  changed silently;
- a carried-forward voucher **can** now be re-tagged, while the same
  company's identical voucher is still a duplicate;
- read-time dedup collapses the re-tagged pair to one and sums to
  ₹42,480, never ₹84,960;
- the rekey migration moves every record, loses none, preserves data and
  provenance, is idempotent, honours `dry_run`, and leaves other entity
  types' keys alone;
- Tier 3 keeps the last surviving copy, still deletes when the named
  counterpart survives, honours a differently-numbered counterpart
  (`"172"` → `"PSI013017144"`), and every entry names a usable
  cross-company counterpart.

## Test suite status

`981 passed, 14 failed` across the data-layer selection. The one failure
this work introduced (`test_cross_company_dedup.py::…_removes_exact_match`,
caused by the first, too-narrow counterpart rule) is fixed.

All 14 remaining were confirmed pre-existing — four by stashing these
code changes and re-running them against the baseline, where they fail
**identically**:

- `test_phase_v3_company_guard.py::…_records_source_company` and
  `test_phase_v3_voucher_detail_ingestion.py::…_when_tally_is_available`
  — both report `PARTIAL_ERROR` instead of `OK` because they patch
  neither `fetch_payables_live` nor the balance-sheet fetch, so
  `run_ingestion()` reaches live Tally. A test-isolation gap.
- `test_tally_ai_agent.py` (2 tests) — fail identically on baseline.
- `test_phase31_…` and `test_phase_v3_golden_eval.py` (3) — documented
  pre-existing in `VERIFICATION_2026-12-09.md` §8.6 and `CLAUDE.md`.
- `test_phase73a_…` (5) and `test_phase5_orchestration.py` (1) — contain
  **zero** references to `tally_history`, `stable_record_key` or
  `compute_stable_key`; phase73a is the known `agent_reports` split-brain
  issue.

## ⚠️ A service restart is required, and has not been done

`keys.py` changed. The **running FastAPI holds the old key logic in
memory**, so a scheduled sync by the un-restarted service would compute
old-style keys, fail to find them, and append a second record for every
voucher — roughly doubling `sales`/`receipt`/`payment`/`journal` in the
store.

Reported figures would stay correct (read-time dedup collapses the pairs),
so this is not a corruption emergency, but the store would bloat and
reconciliation counts would mislead until a re-migration.

Not done: staff may be online. See
`reference/TALLY_RESTORE_RUNBOOK.md` for the exact `CLAUDE.md` restart
sequence to run once the office is closed. No TypeScript or `next-app/`
file changed, so neither needs a rebuild, and Next.js needs no restart.

## Follow-up not done here

`*_detail` entity types still omit `source_company`, so a detail record
carried forward across a company split still cannot be re-tagged, and
detail-level reconciliation remains out of reach. Fixing it requires
migrating the 2,569 `source_stable_key` references in
`business_unit_classification` and `gst_detail` alongside the detail
records themselves — its own reviewed change, not a side effect of this
one.
