# Phase 13 — Customer Identity Architecture Decision

Based on `PHASE13_CUSTOMER_IDENTITY_AUDIT.md`. No customer identity infrastructure was built this phase — this document explains why, evaluates all 5 required options, and states what would change the decision.

## Option evaluation

### Option A — An existing authoritative identifier already exists
**Rejected — false.** The audit found no source, live or file-based, carrying a stable non-name identifier. Not viable because it doesn't exist, not because of any tradeoff.

### Option B — Use GST number where available
**Rejected for now.** GST exists as a field in exactly one source (Quotations) and is populated in only 10 of 28 real records (36%). It is absent from Sales, Outstanding, Billing, Tenders, and Visits entirely.
- Data authority: would be real where present, but far too sparse to serve as a general key.
- Risk: building matching logic around a field present in one-third of one-eighth of the customer-touching surfaces would create false confidence — it would work occasionally and silently do nothing the rest of the time, which is a worse failure mode than not building it (a feature that "sometimes works" is more dangerous than one that visibly doesn't exist).
- Manual maintenance: none required for the field itself, but its sparse capture means someone would still need to backfill it retroactively for it to be useful — itself a data-entry-process change.
- Duplicate risk: low where present and correct, but its low overall coverage limits impact.
- Migration effort: none (field already exists in one source).
- Future scalability: could become viable if quotation GST capture became consistent AND every other source started capturing it too — neither is true today.
- Impact on existing features: none currently depend on it.

### Option C — Create a customer master mapping table
**Not built this phase.** A mapping table is a legitimate long-term answer, but the audit found no safe way to populate it today:
- Data authority: the mapping layer itself would be non-authoritative by design (a lookup aid, never a source of truth) — this part is fine and matches the required architecture (a separate layer, never overwriting Sales/Outstanding/Quotation/Tally data).
- Risk: **high, if seeded by any automated heuristic.** The audit found real UNSAFE matches (parent company vs. branch, e.g. Indian Oil Corporation's 12 regional branches) sitting in the same "one name is a substring of another" pattern as genuine SAFE matches (a single-character typo). No confidence score derived from string similarity alone can reliably tell these apart — confirmed by concrete counter-examples, not a theoretical concern.
- Manual maintenance: real and ongoing — a mapping table only stays correct if every future data-entry-caused new variant gets triaged and mapped, which requires a process change (see Option D), not just a database table.
- Duplicate risk: a table itself doesn't create duplicates, but an incorrectly-approved mapping entry would silently merge two real customers' financial history — the exact failure mode Phase 12 already found and fixed once at the code level (substring matching). A wrong row in a mapping table is the same risk relocated, not removed.
- Migration effort: moderate (schema is simple — canonical ID, list of known aliases per source) but the retroactive backfill of existing historical name variants across 5+ years of data would be substantial manual work.
- Future scalability: good, IF populated correctly and maintained — this is the right end-state shape.
- Impact on existing features: none if built as a genuinely separate, additive layer with no current consumer — but building infrastructure with zero consumers and no safe way to populate it is premature.

### Option D — Manual customer alias mapping
**Not built this phase, but this is the right *mode* if Option C is ever pursued.** The distinction between C and D collapses in practice: any mapping table that avoids the Option C risks above is, by construction, manually curated (D). The audit does not recommend building even the empty structure yet, because:
- No current feature requires it — Phase 11 and Phase 12 both already correctly deferred every feature that would have needed cross-source customer joins (Customer 360 extensions, quotation/visit history integration) specifically pending this decision.
- Building an empty table with no consumer and no committed maintenance process would be speculative infrastructure — the kind of premature abstraction this project's own conventions caution against.

### Option E — Do not implement cross-source identity matching
**This is the decision for this phase.** Justification:
- **Not required**: the acute, live bug (Phase 12's over-merge fix) is already closed at the code level. No currently-planned feature is blocked *only* by the absence of a mapping layer in a way that can't be honestly labeled DATA NOT AVAILABLE / BUSINESS RULE REQUIRED and deferred, as Phase 11/12 already did.
- **Not provably safe**: the audit found real evidence that automated matching produces both correct and dangerous results from the same surface pattern, and no reliable secondary signal (GST/email/phone) exists at sufficient scale to disambiguate.
- **Root cause unaddressed**: data entry has no enforcement today (`client-combobox.tsx` offers a suggestion list but accepts any free text) — this is very likely why name variants keep entering the system. Building a mapping layer to correct for an unenforced entry point treats a symptom, not the cause, and the mapping table would keep falling further behind new variants unless the entry process itself changes too.

## What would change this decision

1. **A data-entry process change**: if desk clerks were required to select an existing customer from a controlled list (no free-text fallback) for new transactions, new name-variant creation would stop, and a mapping table would only need to resolve the existing historical backlog rather than a continuously growing one.
2. **A real, consistently-captured identifier**: if GST capture became mandatory and consistent across Sales, Outstanding, and Billing data entry (not just Quotations), it would become a genuine candidate key rather than a 36%-populated field in one source.
3. **An MD-committed manual curation process**: if the business is willing to have a specific person periodically review and approve customer alias mappings (Option D), the infrastructure becomes safe to build — the code would be simple; the process commitment is the actual prerequisite.

None of these three preconditions exist today. This decision should be revisited if any of them change.

## What remains true and unaffected

- The Phase 12 exact-match fix in `client.py` stands — it is a narrowing, defensive fix, not a step toward cross-source matching, and needs no revision.
- Customer Lookup (`/customer-lookup`) continues to work exactly as it does today: per-source exact lookup, no cross-source bridging, md-only.
- No customer-related feature in this codebase was expanded or restricted by this decision — nothing changed in behavior this phase as a result of Track A.

**Classification: Category D (do not implement) for both Option C and Option D this phase — documented only, per the explicit instruction that a missing business/process prerequisite must not be silently converted into a heuristic.**
