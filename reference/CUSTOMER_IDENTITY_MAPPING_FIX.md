# Customer identity mapping — the 33% of sales vouchers with no customer

2026-12-13. Why a third of sales vouchers had no `canonical_customer_id`,
what was changed, how many remain unmapped and why.

---

## The problem, measured before any change

| | |
|---|---|
| sales vouchers with **no** `canonical_customer_id` | **557 of 1,678 — 33.2%** |
| distinct party names affected | **89 of 372 — 24%** |
| sales value with no customer attached | **₹9,49,88,488 — 32.5% of all sales** |

Those 89 names broke down as 85 `MATCH_REVIEW_REQUIRED`, 3 `CONFLICT`,
and 1 excluded ledger. **Not one was a genuine identity question.** Every
single one was a spelling difference:

```
'BHARAT PETROLEUM CORPORATION LTD.'   ~0.985  'Bharat Petroleum Corporation Ltd.,'
'SENAPATHY WHITELEY PVT LTD'          ~0.963  'SENAPATHY WHITELEY PVT LTD.,'
'S R ENTERPRISES'                     ~0.903  'S.R. ENTERPRISES'
'THE HUTTI GOLD MINES CO  LTD'        ~0.900  'THE HUTTI GOLD MINES COMPANY LTD'
'INDIA GATEWAY TERMINAL (P) LTD'      ~0.903  'INDIA GATEWAY TERMINAL PVT LTD.,'
```

## Root cause — two bugs, one in each half of the pipeline

**1. `normalize_customer_name()` was `strip() + casefold()` and nothing
else.** A single trailing comma made two names different customers. The
matcher then scored them 0.90–0.99 — above its review threshold, below
anything it would merge — so they landed in the review queue.

**2. A party in the review queue was given no identity at all.**
`resolve_or_create_canonical_customer()` returned no
`canonical_customer_id` for `MATCH_REVIEW_REQUIRED`/`CONFLICT`, and
ingestion wrote that `None` straight onto the voucher.

The second is the one that did the damage. The codebase described the
first as "a false negative — safe, not a merge", and for *matching* that
was true. But a voucher with no identity does not merely fail to merge:
**it drops out of every customer-level answer.** HINDALCO INDUSTRIES LTD.,
with ₹51.2 lakh of current-year sales, was reported as a lost customer
for exactly this reason.

## What changed

**`agent_core/customer_history/keys.py` — orthographic normalization.**
Case, whitespace, punctuation, `&`/`and`, and the Indian legal-form
spellings (LTD/LIMITED, PVT/PRIVATE/`(P)`, CO/COMPANY,
CORP/CORPORATION), plus runs of initials (`I O C L` → `iocl`,
`S.R.` → `sr`) and a leading `The`/`M/s`.

**A location or branch suffix is never removed.** Verified against all
372 real party names: this collapses exactly **one** pair (APOLLO TYRES
LIMITED / APOLLO TYRES LTD.) and leaves all 9 Reliance plants, all 4
Bharat Petroleum sites, all 4 Carborundum sites and both Hindalco
entities separate. Abbreviations are not expanded either — `LTD-CHN` is
*probably* Chennai and `SYSTEMS I PVT LTD` is *probably* India, but
"probably" is a guess.

**`agent_core/customer_identity/service.py` — an ambiguous party now
gets its OWN identity.** Never the candidate's; nothing is auto-merged;
the review candidate is still raised for a human. "We are not sure this
is the same customer as X" and "this party has no identity" are no
longer the same thing.

**`scripts/migrate_customer_identity_normalization.py`** — re-normalizes
the stored keys (IDs are **not** recomputed, so no stored reference is
orphaned), merges records that now share a key, and re-resolves every
voucher.

**Duplicate merges: 28 groups, 56 records**, every one visibly the same
company — `L & T`/`L&T`, `IOCL Gujarat`/`I O C L- GUJARAT`, `NTPC
LIMITED`/`NTPC LTD`, `MAGTORQ PRIVATE LIMITED`/`MAGTORQ PVT LTD`. The
absorbed record is **kept**, marked `merged_into`, so any stored
reference still resolves; its name becomes an alias on the survivor. The
survivor is deterministic (earliest `first_seen`, then lowest id), so a
re-run picks the same one.

Two follow-on gaps in `review.py` were found and fixed: approving a merge
now retires the provisional identity (otherwise two live records would
claim the same name), and rejecting one no longer overwrites the existing
record and discard its accumulated history.

## Results

| | before | after |
|---|---|---|
| sales vouchers with no customer | 557 (33.2%) | **1** |
| sales value with no customer | ₹9,49,88,488 | **₹4,956** |
| distinct canonical customers | 1,026 | 1,066 (+68 new, −28 merged) |

**The one remaining voucher is correct, not a miss.** It is
`PMB/26-27/O-153`, a ₹4,956 **cash sale** whose party is the `Cash`
ledger. A bank/cash ledger is the counterparty on a transfer, not a
customer, and the non-customer-ledger exclusion deliberately keeps it
without an identity. 2,607 such voucher rows across all entity types are
excluded the same way.

### Against the acceptance criteria

**"Lose / gain must give the same answer regardless of spelling"** —
computed both ways, by name and by canonical id:

| cohort | by name | by canonical id |
|---|---|---|
| LOST (2025-26, not 2026-27) | 96 customers, ₹1,75,81,933.36 | 96 customers, ₹1,75,81,933.36 |
| GAINED (2026-27, not 2025-26) | 76 customers, ₹2,47,77,651.13 | 75 customers, ₹2,47,72,695.13 |

LOST is identical to the paisa. Before the fix the id-based cohort
reported **132** lost against the correct 96 — 36 live customers wrongly
declared lost.

**GAINED differs by exactly one entry, and the id-based side is the
correct one** (re-measured 2026-12-14; an earlier version of this table
reported 76/₹2,47,77,651 on both sides, which was wrong). The difference
is ₹4,956 — the single `Cash` voucher described above. Grouping by
*name* treats the string `Cash` as a customer that first appears in
2026-27 and therefore counts it as newly gained; grouping by canonical
id correctly leaves it out, because a cash ledger has no customer
identity by design. So the two groupings agree on every real customer
and disagree only about whether a cash ledger is one.

That is the honest statement of the acceptance criterion: **spelling no
longer changes the answer** — which is what was broken — but a
name-grouped cohort query still has a separate, pre-existing flaw of its
own, in that it cannot tell a ledger from a customer. A cohort question
should be grouped by `canonical_customer_id`, with `NOT EXISTS` (never
`NOT IN`); that guidance is in the data dictionary and the analysis
prompt.

**"Must match Tally ledger-wise sales"** — grand total ₹29,21,35,189.33;
summed per canonical id ₹29,21,35,189.33; summed per ledger name
₹29,21,35,189.33. Difference 0.00 both ways, and the top-5 ranking is
identical by either grouping.

**HINDALCO** now carries one id across all three fiscal years
(₹53.76L / ₹54.25L / ₹51.25L) and is no longer reported as lost. Its
Kerala site remains a separate customer, as it should.

## Eval

**131/131** (125 + 6 new identity cases, en/hi/hinglish). The new cases
are deliberately not tautologies — the SQL groups by
`canonical_customer_id` while the independent pandas side recomputes the
same cohort by resolved customer *name*. Mutation-tested:

```
PASS  correct (NOT EXISTS on canonical_customer_id)
FAIL  TRAP A: NOT IN on canonical ids   -> SQL returned 0 rows, independent returned 5
FAIL  TRAP B: wrong cohort key          -> row 1 key mismatch
```

Note the `NOT IN` trap **still bites** after the fix, because the cash
sale's legitimate NULL is enough to empty the result set. That guidance
stays in the data dictionary and the analysis prompt; the now-false claim
that "a third of vouchers have a NULL id" was removed from both.

## Known limitations

- **38 of the 89** got their own new identity rather than joining an
  existing one. That is correct where they are genuinely distinct
  (HINDALCO INDUSTRIES LTD. is not the Kerala site), but a few are
  abbreviations the normalizer deliberately refuses to guess —
  `CARBORUNDUM UNIVERSAL LTD-CHN` vs `Carborundum Universal Ltd- Chennai`,
  `JOHN CRANE ... SYSTEMS I PVT LTD` vs `... Systems India Pvt Ltd`.
  Both pairs are **almost certainly** the same customer; both are sitting
  in the review queue for a human. There are **319 pending reviews** in
  total.
- **Branch vs parent is unresolved by design.** Whether the 9 Reliance
  plants should roll up to one "Reliance" for a top-customer ranking is a
  business decision, not a matching problem. They are currently 9
  customers.
- **The migration is slow** (~20 minutes): the identity store rewrites
  its whole 8 MB JSON on every record save, and the migration saves
  ~1,100 times. Fine for a one-off, but a batched save would be worth
  adding before anyone runs it routinely.

## Follow-up, 2026-12-14 — two entity types the backfill never covered

Re-verifying the above against the live store found one more record with
a NULL id that should have had one: `ADITYA INTERNATIONAL CO.`, a real
supplier, on its single Debit Note — while the same party carried
`cust_8bf989f65e12a562` correctly on all 12 of its `purchase` vouchers.

Cause: `scripts/migrate_customer_identity_normalization.py`'s
`VOUCHER_ENTITY_TYPES` listed nine entity types, but
`agent_core/tally_history/ingestion.py` tags eleven — `purchase_return`
and `contra` were missing, so the 2026-12-13 backfill examined neither
and left both on their pre-fix ids. `contra` turned out to have no
affected rows (all 194 are bank/cash transfers, correctly excluded);
`purchase_return` had the one.

Both types were added to the list and the migration re-run. It is
idempotent: step 1 reported 0 re-normalizations and 0 merges (the
2026-12-13 run had converged) and the backfill changed exactly 1 record.
The analytics store was rebuilt afterwards.

The list and ingestion's tagging scope are now pinned together by
`tests/test_customer_identity_normalization.py::
TestBackfillCoversEveryTaggedEntityType`, which fails with the exact
missing type names if they ever drift apart again (mutation-verified).
`stock` stays deliberately out of the list and has its own assertion.

### Unmapped rows that remain, by table (after this follow-up)

| table | rows | no id | why |
|---|---|---|---|
| sales | 1,678 | **1** | the ₹4,956 `Cash` sale |
| purchase | 108 | 0 | — |
| sales_return | 29 | 0 | — |
| purchase_return | 2 | **0** | was 1 before this follow-up |
| receipt | 1,667 | 95 | all bank/cash/suspense ledgers |
| payment | 3,501 | 2,495 | all bank/cash ledgers |
| journal | 1,868 | 556 | 543 have no party at all; the rest are cash/internal |
| sales_tax | 1,685 | 8 | 7 have no party; 1 is the `Cash` sale |

Checked directly rather than assumed: **zero** of the unmapped parties in
`receipt` or `journal` belong to a Tally Debtors group — i.e. not one of
them is a customer. `quotations` (10) and `tenders` (28) still carry
unmapped rows; those come from the desk Excel/JSON sources, resolve
read-only via `loaders._canonical_id_for()` (which by design never
creates an identity on a rebuild), and are out of scope here.

## Backup

`backups/customer_identity_fix_20261213_214940/` — the identity store,
the analytics DuckDB, and the 32 MB voucher store, all taken before any
write. The migration is also re-runnable and deterministic.
