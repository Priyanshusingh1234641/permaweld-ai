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
| LOST (2025-26, not 2026-27) | 96 customers, ₹1,75,81,933 | 96 customers, ₹1,75,81,933 |
| GAINED (2026-27, not 2025-26) | 76 customers, ₹2,47,77,651 | 76 customers, ₹2,47,77,651 |

Identical, to the rupee. Before the fix the id-based cohort reported
**132** lost against the correct 96 — 36 live customers wrongly declared
lost.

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

## Backup

`backups/customer_identity_fix_20261213_214940/` — the identity store,
the analytics DuckDB, and the 32 MB voucher store, all taken before any
write. The migration is also re-runnable and deterministic.
