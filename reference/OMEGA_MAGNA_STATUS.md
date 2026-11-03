# Omega/Magna Status — what the two words actually mean in this repo

**Read-only research. No code changed.**

## The short answer

"Omega Magna" refers to **two completely unrelated things** that happen to share the same two
words. This is a genuine, easy-to-make confusion — worth keeping straight going forward.

| | **(A) Permaweld's own OMEGA and MAGNA product lines** | **(B) `agent_core/omega_magna/` — a prospective second business** |
|---|---|---|
| What it is | Two of Permaweld's **own real Tally stock groups** — existing products, existing sales | A **not-yet-started integration** for a different business entity ("Demo Contact 01"), given this codename |
| Evidence | Real stock groups confirmed live from Tally: OMEGA, MAGNA, VALVES, TLV Traps, Services, CORIUM, CTRL, Finalloy, COATING PAINT, VELPLEX, ZETA LUBE (11 total, under "Primary") | `OMEGA_MAGNA_DATA_READINESS_AUDIT.md` (repo root) + `OMEGA_MAGNA_SAMPLE_DATA_CHECKLIST.md` (repo root) |
| Real data you've already seen | "Omega 85", "Omega 77", "Omega 99" (stock/sales); "Magna 303", "Magna 405", "Magna 100", "Magna 307" (stock, pack-size SKU variants); "MAGNA 303 - 10G - 3.17MM" (sales register) — all genuine Permaweld products belonging to these two real Tally stock groups | **Zero real data exists.** No sample file has been received yet. |
| Code | `agent_core/tally_history/business_unit_classification.py` | `agent_core/omega_magna/contract.py` + `__init__.py` only |
| Status | Classification logic built and tested; not yet wired into any UI page or AI tool | Deliberately just a data **contract** (dataclasses) — no normalize function, no store, no tool, no calculation, by explicit design |

**Bottom line:** when this document (or anyone) says "Omega" or "Magna" meaning Permaweld's own
products, that's (A) — real, live, already in the sales/stock figures you see every day. When
this document says "Omega/Magna integration" or references `agent_core/omega_magna/`, that's
(B) — a second, external, unstarted business onboarding. **They must never be merged or
cross-referenced; the (B) module's whole design is built to stay isolated from (A)'s figures.**

---

## (A) Permaweld's own OMEGA and MAGNA — what exists

`agent_core/tally_history/business_unit_classification.py` (Phase 101, "Complete TallyPrime Data
Extraction") classifies individual sales/purchase **inventory lines** (not whole vouchers — one
voucher can span multiple business units) into one of 5 canonical labels, using the **real,
Tally-verified Stock Group master** as evidence — never a keyword guess on the product name
string:

| Real Tally stock group | Canonical label |
|---|---|
| OMEGA | `OMEGA` |
| MAGNA | `MAGNA` |
| VALVES | `VALVE` |
| TLV Traps | `TLV` |
| Services | `SERVICES` |

Every other real stock group (CORIUM, CTRL, Finalloy, COATING PAINT, VELPLEX, ZETA LUBE) is kept
under its own real name rather than being forced into one of the five, or dumped into
"Unclassified" — the code's own comment is explicit that under-classifying good evidence is as
wrong as over-classifying weak evidence. "Unclassified / Needs Review" is reserved for exactly
one case: an inventory line naming a stock item with no match at all in the stock-item master
(e.g. since renamed/deleted).

One flagged-but-unconfirmed mapping in the code's own comment: the directive's "TLC" is assumed
to mean the "TLV Traps" group ("this company's real, only steam-trap product line") — the code
explicitly says this needs user confirmation, never silently assumed. **Open question for you:**
confirm "TLC" = "TLV Traps".

**What's missing:** this classification function is built and unit-tested (`tests/
test_phase101_business_unit_classification.py`, `tests/test_phase103_store_concurrency_fix.py`)
and used internally by `agent_core/tally_history/keys.py`, but a repo-wide search found **no
FastAPI router and no Next.js page** that surfaces a business-unit breakdown (e.g. "sales by
OMEGA vs MAGNA vs VALVE") anywhere in the UI yet. The classification exists; a report/page built
on top of it does not.

---

## (B) `agent_core/omega_magna/` — the prospective second business

From `OMEGA_MAGNA_DATA_READINESS_AUDIT.md` (dated 2026-10-11, read-only architecture audit) and
`OMEGA_MAGNA_SAMPLE_DATA_CHECKLIST.md` (a data request addressed to "Demo Contact 01"):

**What it actually is:** preparation to onboard a **second business/client's own data** into this
same app — explicitly NOT a Permaweld product line. The audit's own stated rule: *"Existing
Permaweld calculation functions are never modified to 'also handle' Omega/Magna inline; a
parallel, business-unit-scoped reader is built instead."* Every record this module will ever
produce carries a mandatory `business_unit: "omega_magna"` tag, enforced by
`validate_business_unit()`, specifically so it can never silently contaminate Permaweld's own
sales/outstanding/stock totals.

**What exists today:**
- `agent_core/omega_magna/contract.py` — three dataclasses only (`OmegaMagnaCustomerRecord`,
  `OmegaMagnaTransactionRecord`, `OmegaMagnaStockSnapshotRecord`), each requiring `business_unit`
  with no default. No landed-cost/batch/weight fields — the audit found **zero precedent**
  anywhere in this codebase for landed cost or batch costing, so none was guessed into the
  contract.
- `tests/test_phase84b_omega_magna_isolation.py` — tests the contract's shape AND tests that
  nothing beyond the contract exists yet (so a future addition can't sneak in without this test
  being updated).

**What's deliberately NOT built, by explicit design (not an oversight):**
- No `normalize.py` (would parse a real source file — doesn't exist because no real sample has
  been received)
- No store (JSON/SQLite)
- No AI tool / Claude integration
- No calculation of any kind (valuation, %-of-total, working capital)

**What's blocking progress:** `OMEGA_MAGNA_SAMPLE_DATA_CHECKLIST.md` is a real, still-open request
to "Demo Contact 01" for 10-20 rows each of customers / sales-transactions / stock, with explicit
open questions (monetary value per line? product code vs free-text name? batch tracking at all?
landed-cost breakdown? stock valuation method? source system — Tally export or manual
spreadsheet?). **No sample has arrived** — found no data file, no normalize module, nothing
beyond the contract. The recommended next step (per the audit's own Section 8) is unchanged:
obtain one small real sample before writing any parsing/calculation code against guessed columns.

**Also found while auditing this:** the same audit documents several real gaps in Permaweld's
OWN (not Omega/Magna's) existing calculations — no independent stock-valuation engine (the only
`value` field is a stale Tally-passthrough SQLite column with zero test coverage), no
%-of-total-sales ranking for products/customers (only a single-top-entry concentration-risk
check exists), and `smart_accounts.py::calculate_working_capital()` uses three hard-coded
arbitrary multipliers (`* 5000`, `* 0.15`, `* 0.20`) and a hard-coded USD rate rather than real
costing. These are real, separate findings worth tracking even though they're not specific to
Omega/Magna — flagging here since they surfaced during this research and may be relevant to
Part 3 (Data Analyst AI) or Part 4 (Stock Calculator).

## Open questions for you

1. Does "TLC" in your own usage mean the "TLV Traps" Tally stock group? (code currently assumes
   so, flagged as unconfirmed)
2. Who is "Demo Contact 01" / what business is "Omega Magna" (B) actually for? The audit/checklist
   treat this as already known to you — this research found no description of the business
   itself (what it sells, its relationship to Permaweld, if any) anywhere in the repo.
3. Has the sample data requested in `OMEGA_MAGNA_SAMPLE_DATA_CHECKLIST.md` been sent by any
   channel outside this repo (email, WhatsApp)? If so, Part 2/7 of MASTER TASK v3 may want to
   pick this up as a real import rather than leaving it blocked.
