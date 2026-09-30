# Phase 19, Part 12 — MD Decisions Required

Every item below was first asked in `PHASE13_MD_DECISION_QUESTIONS.md`. Re-confirmed this session: **no answer to any of these 10 questions has been received in any phase since they were first asked.** Nothing here is a new question — this is the same list, re-verified still open, and now grouped by priority per this phase's instructions. Where a "default" is listed, it is either explicitly "None" (no defensible engineering basis exists) or is clearly marked as an engineering observation about current practice, never disguised as a business recommendation.

## HIGH PRIORITY — quick decisions, no data-collection dependency, unlock the most value per decision

### 1. What counts as a "significant" change?
**Decision required**: a percentage, a fixed rupee amount, or a "happens N times in a row" rule for flagging a customer's order drop, a sales drop, or repeated automation failures as noteworthy.
**Why it matters**: without it, the system can only show raw numbers, never say "this is big enough to matter."
**Unlocks**: C3 (customer growth/decline flagging), F4 (major sales drop alert), F5 (automation failure alert threshold), and eventually E6 (anomaly detection, once snapshot history also accumulates).
**Options**: a % change; a fixed ₹ amount; a consecutive-occurrence count.
**Default**: None. Note: `agent_core/config/monitoring_thresholds.py` already contains internal engineering constants (15%, 20%) used by some agents for their own technical filtering — re-confirmed this session these were never presented to you for approval and must not be assumed to be your intended business threshold.

### 2. Should we set a sales target?
**Why it matters**: the system can show sales history/trends but never "ahead of or behind plan."
**Unlocks**: C1 (monthly target vs. actual).
**Options**: one overall monthly target; a per-category target; a per-salesperson target (would also require recording who made each sale — not tracked today); no target.
**Default**: None — no existing practice to base one on.

### 3. Should we set a collection target?
**Why it matters**: the system can show current outstanding and who's overdue, but not "on pace to collect what we planned."
**Unlocks**: B2 (collection target vs. actual).
**Options**: fixed monthly ₹ target; weekly target; % of current outstanding per period; no target.
**Default**: None.

### 4. What counts as a "repeat" customer, and what counts as a "new" one?
**Why it matters**: needed to honestly report how much business comes from returning vs. new customers.
**Unlocks**: C6 (repeat customer analysis), C7 (new customer analysis).
**Options for "repeat"**: bought in ≥2 financial years; ≥2 separate purchases regardless of timing. **Options for "new"**: first-ever appearance; first appearance in the selected year.
**Default**: None — either interpretation is defensible.

### 5. When should a customer be considered "lost"?
**Why it matters**: lets the system flag customers who haven't ordered in a while, so someone can follow up.
**Unlocks**: C5 (lost customer detection).
**Options**: no order in 12 months; no order since the start of the current financial year; no order across 2 full financial years.
**Default**: None.

## MEDIUM PRIORITY — needs more than a quick decision (data collection, or downstream of another decision)

### 6. What should count as "low stock" for each product?
**Why it matters**: every product currently uses the same flat <5-unit rule regardless of how fast it moves.
**Unlocks**: A2 (per-product minimum stock), and indirectly A1/A5 (reorder recommendations with a real quantity).
**Options**: a specific number per product (~140 products, most accurate, most setup work); a number per category (5 categories, quicker, less precise); keep the current flat rule.
**Default**: None — no minimum-stock figures are recorded anywhere today. This is a master-data collection task (per-product entry), not just a one-line decision — plan accordingly.

### 7. Should we combine multiple signals into a single customer "risk score"?
**Why it matters**: the existing Critical/High/Medium/Low flag (real, already live) only looks at outstanding aging/amount; a combined score would add payment history and buying trends.
**Unlocks**: D7 (customer risk summary) — but this is downstream of Decision 9 below (customer identity), since a combined score compounds any identity-matching risk.
**Options**: keep the current flag only; build a combined score later, only once customer records are more reliably linked; skip entirely.
**Default (engineering observation, matches current practice)**: keep the current flag only — this avoids the identity-matching risk described in Decision 9 and is what the system already, safely, does.

### 8. When we're out of stock, how much should the system suggest reordering?
**Why it matters**: the system already flags which out-of-stock products are worth reordering (based on real recent activity) but never suggests a quantity, since no lead-time or reorder formula exists.
**Unlocks**: D (reorder quantity rules), a refinement of the already-live A6 candidate list.
**Options**: a fixed amount you specify per product; a formula based on recent sell-through rate (needs current sales/dispatch data kept up to date); keep it as-is (flag only, no quantity); skip quantity suggestions entirely.
**Default (engineering observation, matches current practice)**: keep it as-is — this is what the system already does today and requires no new decision unless you want more.

## FUTURE — lower urgency, or already effectively resolved

### 9. Should the system try to automatically match the same customer across different records?
**Why it matters**: the same real customer is sometimes recorded slightly differently across sales/billing/tender/outstanding data. Automatic matching risks incorrectly merging two different real customers (this has happened before and was fixed).
**Current status**: **already decided, and already in effect** — Phase 13 chose to leave records exactly as they are (no cross-source matching), which remains this project's mandatory rule through Phase 19. This is not a blocking pending decision; it is listed here only in case you want to revisit it.
**Unlocks (if changed)**: D1-D8 (all Customer Intelligence extensions), parts of C3/C5/C6/C7, I1/I4 (customer-specific voice queries).
**Options**: leave as-is (current, safer state); require staff to pick an existing customer name from a list at entry time (a process change, not a system change); manually review and link records over time with sign-off; something else.
**Default**: leave as-is (matches current practice) — none of the other options are things the system can safely do without your involvement.

### 10. Do you want to compare performance across desks/departments?
**Why it matters**: sales entry, collections, tender, and stock are different kinds of work with no obvious shared scale.
**Unlocks**: E4 (department performance comparison).
**Options**: skip this (departments are too different to compare fairly); define a separate, specific measure per department instead of one shared scorecard.
**Default (engineering observation, matches the assessment already given previously)**: skip this — comparing fundamentally different jobs on one scale tends to mislead.

## What happens next

Unchanged from Phase 13: once any of the above is answered, only the feature(s) tied to that specific decision get built, using exactly the numbers/rules given — nothing guessed, nothing assumed. Everything left undecided stays exactly as it is today.
