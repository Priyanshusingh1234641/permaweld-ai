# Phase 12 — Customer Matching Risk Review

Performed before any customer-intelligence expansion, per explicit instruction. Independently re-verified against current source and live data this session (not blindly trusted from Phase 11).

## What was reviewed

`fastapi_service/routers/client.py` (`client_list()`, `client_profile()`) and its only real consumer, `next-app/app/(dashboard)/customer-lookup/page.tsx` (md-only, via `INTELLIGENCE_ROLES = ["md"]`, matching the backend's `requireRole("md")` on `server/src/routes/client.routes.ts` — confirmed no frontend/backend role mismatch). Confirmed by grep this is the **only** production consumer of `/client/:name` anywhere in `next-app` or `web/` — `client-combobox.tsx` (used by `outstanding-update-form.tsx`) only calls `/client/list` for a data-entry autocomplete `<datalist>`, never the risky lookup endpoint, and never performs matching itself (a desk can pick an existing name or type a new one — free text, stored as-is).

## What was found: a real, live, quantified bug — not a theoretical risk

`client_profile()` matched customer identity across sales, billing, tender, and outstanding data using `pandas.Series.str.contains(name, case=False, na=False)` — **substring** matching, not exact matching. Every caller passes an exact name already selected from `client_list()`'s own dropdown (confirmed: no free-text search UI exists anywhere), so the intent was always "find this exact customer," never "search."

**Concrete, quantified, currently-live bug found by direct query against real data**: selecting `"Demo Customer 18"` from the actual current Customer Lookup dropdown returned **₹82,950** in sales revenue — the correct figure for that entity alone is **₹40,950**. The substring match silently swept in `"Demo Customer 04"` as well, a **2.03x overstatement** shown to the MD as if it were one entity's true number.

A systematic scan of the real, current dropdown scope (`load_register_by_year()` on the latest year, 87 real entries) found **5 such live self-collisions** in today's data:
```
'Demo Customer 25' ⊂ 'Demo Customer 12'
'Demo Customer 18' ⊂ 'Demo Customer 04'
'Demo Customer 46' ⊂ 'Demo Customer 31'
'Demo Customer 46' ⊂ 'Demo Customer 27'
'Demo Customer 16' ⊂ 'Demo Customer 02'
```
A broader scan across all 5 years of sales history (506 unique names) found 44 such collision pairs, including a severe case: `'Demo Customer 17'` is a substring of 12 separate real regional branch entries (Digboi, Guwahati, Haldia, Mathura, Vadodara, Chengelpet BP, Coimbatore BP, Silchar BP, Paradip, Paradip Petrochemica, Shimoga BP, Thimmapur BP) — confirming this class of bug is not an edge case, it recurs across the real customer base whenever one entity's name happens to be a prefix/substring of another's (parent company vs. named branch/unit/site is the dominant real-world pattern).

## Second, separate finding: cross-source name-convention mismatches (false negatives)

Independently verified: the sales register uses long, formal legal-entity names (`"Demo Customer 25"`, `"Demo Customer 12"`), while tender data for the same real business uses short, informal branch names (`"Demo Customer 55"`, `"Demo Customer 34"`, `"Demo Customer 39"`, `"Demo Customer 55(Bangalore)"`). Because `client_profile()`'s cross-source queries check "does the tender/billing/outstanding name **contain** the (long) sales-register name," and a short string cannot contain a longer one, this pairing was **already returning zero tender results** even before this fix — a silent false negative (the Tenders panel would show empty, not wrong-but-plausible numbers). This is a real but lower-severity risk than the over-merge case: it under-reports (shows nothing) rather than misrepresenting a figure as correct when it's actually a wrong composite.

Confirmed: no existing normalization, fuzzy-matching, or canonical-ID logic exists anywhere in the repo (grep across `agent_core/`, `server/`, `fastapi_service/`, `utils/` for "normalize", "fuzzy", "canonical", "match_customer" — zero hits).

## The four required determinations

**A. Is the current matching safe enough for existing features?**
**No.** The Demo Customer 51/NTPC/Demo Customer 55/SEG collisions above are live, present-day, quantified data-integrity defects in the one page that uses this matching (Customer Lookup, md-only) — not a hypothetical future risk.

**B. Which existing pages/features are affected?**
Only `next-app/app/(dashboard)/customer-lookup/page.tsx` (Customer Lookup). No other page, and no data-entry/write path, is affected — `client-combobox.tsx` never performs matching, only offers a plain list. No other Smart Feature (OutstandingAgent, SalesIntelligenceAgent, InventoryAgent, alert lifecycle, daily snapshots) uses this matching logic at all — this risk was fully contained to one page before this fix, and remains fully contained now.

**C. Can a safe normalization-only improvement be made?**
**Yes, and it has been implemented this phase.** `client.py`'s 4 `.str.contains()` calls were replaced with a new `_exact_match()` helper: strip whitespace + casefold, then **exact** equality — never substring. This is a strictly narrowing change:
- It closes every over-merge collision found above (verified: `client_profile("Demo Customer 18")` now returns exactly ₹40,950, with `sales_history` containing only rows whose `client_name` is exactly `"Demo Customer 18"`).
- It cannot introduce a *new* false positive anywhere, by construction (exact match is strictly more conservative than substring match).
- It does **not** fix the cross-source false-negative problem described above — those queries were already returning nothing before this fix and continue to return nothing after it (no regression, no improvement there — see D).
- No business rule was invented — this is a correctness fix (stop combining data that was never the same entity), not a judgment call about which entities should be merged.

Regression tests added: `tests/test_phase12_client_matching.py` (8 tests — the helper function in isolation, plus a real-data integration test confirming the Demo Customer 51 fix holds end-to-end). All pass.

**D. Does fixing the cross-source name-convention mismatch require a canonical customer ID?**
**Yes.** `CANONICAL CUSTOMER ID REQUIRED.` The real evidence (formal legal names in sales vs. informal branch names in tender data) is not a spelling/whitespace/case problem that normalization can safely close — stripping suffixes like "Pvt Ltd"/"Limited"/punctuation risks coincidentally conflating two genuinely different companies who happen to share a common word (the same class of risk this review just fixed in the other direction). Making tender/billing/outstanding data reliably findable from a sales-register name requires either:
- a maintained canonical customer ID that every desk's data entry maps to at entry time, or
- an explicit, MD-approved mapping table (e.g. "Demo Customer 39" ↔ "Demo Customer 12") maintained as real business data, not inferred by code.

Neither is invented here, per instruction. This gap is tracked as Gap 8 in `PHASE11_DATA_GAPS_AND_REQUIREMENTS.md` and remains open.

## Decision for the rest of Phase 12

Per this review, no further Customer Intelligence expansion is undertaken this phase (Customer 360 already exists and is the sole affected surface; the fix above hardens it, it is not extended). Any future per-customer feature that needs to join sales data with billing/tender/outstanding data by name remains blocked on Gap 8 (canonical customer ID) — this includes quotation history and visit history integration into the customer profile, neither of which was built this phase for that reason.

## Files changed for this part

- `fastapi_service/routers/client.py` — substring → exact-normalized match (4 call sites), new `_exact_match()` helper.
- `tests/test_phase12_client_matching.py` — new, 8 tests, all passing.
