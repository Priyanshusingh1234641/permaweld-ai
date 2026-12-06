# PermaBot — answer any business question

**Date:** 2026-12-06 · **Branch:** `feat/dashboard-3d-redesign`

Goal, as set: *"PermaBot must answer ANY business question about
Permaweld's data like ChatGPT/Claude would — English / Hindi / Hinglish —
accurately, from the synced Tally data ... Not limited to fixed tools or
fixed questions. Rules: code calculates, AI explains; read-only; never
invent numbers."*

---

## 1. Diagnosis — what was actually broken

All eight questions were run against the real assistant (in-process, as
`test_qa`, role `md`, read-only). **Six of the eight failed.** Every
failure was silent: no error, no exception, no log line — just a wrong or
refused answer.

| # | Question | Before | Root cause |
|---|---|---|---|
| 1 | Which company buys the most product? | Asked a confused clarifying question | **Masking false positive.** The ordinary word **"product"** matched a real customer whose name contains PRODUCT. Claude received *"which company buys the most &lt;that customer&gt;"* — unanswerable. |
| 2 | mera kaun sa product sabse zyada bika…? | Same confusion, in Hinglish | Same word, same cause. |
| 3 | Top 5 customers this FY | *"both times the tool returned a withheld: masking failed result"* — **104 seconds** | **Masking could not mask real names**, so the outbound guard withheld the entire tool result. |
| 4 | Top 5 products by value and by quantity | Product **groups** only, and one group mislabelled as a customer | No per-SKU dimension existed; the group name "OMEGA" was masked to a customer token. |
| 5 | Omega Magna sales year-wise | Refused — *"no VERIFIED customer matching OMEGA COOLING SOLUTIONS"* | **"Omega"** matched a real customer ledger named OMEGA COOLING SOLUTIONS. |
| 6 | Who are our top 5 suppliers? | *"masking/data-withholding error… I don't have another tool"* | Same withhold bug, **and no supplier concept existed anywhere** in the analytics store. |
| 7 | Kisne sabse zyada outstanding rakha hai? | Correct figures, but leaked internal wording: *"identity token JSW ENERGY LIMITED se masked hai"* | Nothing told the model a token is simply how a name is written for it. |
| 8 | Compare Apr–Nov sales 2026 vs 2025 | **Correct** | — |

### The two mechanical bugs behind five of the six

**Bug A — a stoplist that could never keep up.** `find_customer_name_spans()`
matched a customer on a *single distinctive word*. "products" was on the
stoplist; **"product" was not**, so it looked distinctive and matched.
Our own product-family names (OMEGA, MAGNA) were not on it either.

**Bug B — real names that could not be masked, so results were withheld.**
`_full_name_pattern()` joined a name's words with `\s+` — whitespace
only. Real Tally ledger names contain punctuation between their words.
Confirmed against the live identity store, **13 real customers could
never be masked**, among them:

```
ITC LIMITED - CHENNAI     I O C L- GUJARAT      BEML LTD - KGF
SEG Automotive India Pvt. Ltd-Hassan            NLC INDIA LIMITED
TLV PTE LTD               Mr, SRINIVAS          LVS COMPANY
```

Each then tripped `assert_no_known_sensitive_name()` (which matches the
display name exactly, punctuation included) and **the whole tool result
was withheld**. Two further contributors: `display_name` was never a
pattern source at all, and a candidate with no word ≥ 4 characters
("TLV PTE LTD") was dropped entirely — yet still blocked the guard.

**Bug C — a guard that could never be satisfied.** The guard's
significance floor counted *string length*, so `"L & T"` (5 characters,
2 alphanumeric) was in it — while being structurally impossible to mask.
Four real outstanding rows were permanently withheld.

### Automation kill switch

**The kill switch is ON** (`data/agent_reports/automation_kill_switch.json`,
`active: true`) and **does not block PermaBot.** Verified by reading every
enforcement point: `MultiAgentOrchestrator.run()`,
`automation_trigger.py`, and three Gmail routes. PermaBot's tools reach
`AgentDispatcher.dispatch_one()` directly, which has no kill-switch
check. The one correct interaction is `control_automation`'s run-now,
which is blocked — as intended. **No change needed, and none made.**

---

## 2. Data layer

One read-only analytics store (DuckDB), now with a documented view per
business concept.

**New tables** (`agent_core/analytics_store/loaders.py`):
`customers` (980) · `suppliers` (391) · `products` (284) ·
`sales_tax` (1,578) · `purchase_tax` (90).

**New views** (`agent_core/analytics_store/ask_views.py`) — 21, created as
**TEMP views on a read-only connection**, so the definitions live only in
code, always match what is running, and need no rebuild, while the
database file stays physically unwritable:

`v_customers` `v_suppliers` `v_products` `v_sales_lines`
`v_sales_vouchers` `v_sales_tax` `v_sales_returns` `v_purchase_vouchers`
`v_purchase_lines` `v_purchase_tax` `v_receipts` `v_payments`
`v_outstanding_bills` `v_outstanding_ledger` `v_payable_bills` `v_stock`
`v_gst_monthly` `v_quotations` `v_tenders` `v_fiscal_years`
`v_data_freshness`

Each view normalises Tally's sign conventions to positive, precomputes
`fiscal_year` (April–March) and `month`, and joins customer, supplier and
product names in. **Every table and column is documented once**, in
`ask_views.py`, and that same text is what the model is given — so the
prompt and the database cannot disagree. Human-readable copy:
[`reference/PERMABOT_DATA_DICTIONARY.md`](PERMABOT_DATA_DICTIONARY.md),
regenerated by `scripts/generate_permabot_data_dictionary.py`.

### Two data-correctness findings made while building this

1. **Cancelled vouchers were in product-level sales.** The voucher-level
   `sales` table excludes them; the voucher *detail* entity does not, so
   `sales_detail_lines` carried 7 rows belonging to cancelled invoices.
   In today's data each has a NULL product, quantity and amount, so **no
   rupee figure was ever wrong** — but they counted in any line count, and
   nothing guarantees the next cancelled voucher is as harmless. Now
   excluded at the view.
2. **A few detail records have no voucher-level counterpart** — one
   non-cancelled sales voucher (`PMB/26-27/CM-012`) and three purchase
   vouchers. GST therefore gets its own views at its own grain
   (`v_sales_tax`, `v_purchase_tax`), documented as authoritative for GST,
   rather than being silently under-reported through a join. **Not
   reconciled, not hidden** — stated in the dictionary.

---

## 3. Query tool

`agent_core/analytics_store/sql_tool.py` — the model writes SQL, code
decides whether it may run, code runs it, the answer is built from the
returned rows only. **Six independent layers**, each tested:

1. The connection is physically **read-only** (`read_only=True`).
2. **External access disabled** — no file, HTTP or S3 read from a query.
3. **DuckDB's own parser rejects every non-SELECT statement** — verified
   for DROP / UPDATE / DELETE / INSERT / CREATE / ALTER / ATTACH / COPY /
   PRAGMA / INSTALL / LOAD / EXPORT. Not a keyword blocklist.
4. **Allowlisted tables, read off the parse tree** — so a table hidden in
   a subquery, a CTE or a set operation is caught identically, and a table
   name inside a string literal is correctly ignored. The raw base tables
   are *not* reachable; only the views are.
5. **No table functions, no schema/catalog qualification.**
6. **Row cap (500), default LIMIT (200), 20-second wall clock.**

**Every query is logged** to `data/analytics_store/sql_query_log.jsonl` —
851 entries so far (839 success, 11 refused, 1 query error).
`query_metric` remains available and unchanged.

On failure the tool returns a message written for the model to act on
("Table 'sales' is not available. The tables you may query are: …"), and
the prompt instructs up to **three fix-and-retry attempts** before
admitting defeat — never "I can't find it", and never asking the user for
an internal id.

---

## 4. Masking no longer breaks answers

| Fix | Effect |
|---|---|
| `_solo_blocked()` — one decision point, covering the business list, ordinary English/Hindi question vocabulary, **singular/plural siblings**, and our own product-family names | Questions 1, 2, 5 answer correctly |
| `_full_name_pattern()` joins words with `[^0-9A-Za-z]+` | All 13 unmaskable real names now mask |
| `display_name` added as a full-name source | A name whose display form differs from its normalised form now masks |
| A candidate with no long word is kept for its full name alone | "TLV PTE LTD" masks |
| The outbound guard's floor counts **alphanumerics**, not string length | "L & T …" rows no longer withheld forever |
| Prompt: a token **is** the entity's name, already resolved, rendered as the real name — never mention masking, tokens, ids or verification | Question 7's leak gone |

**Also a 150× latency fix.** Masking recompiled and ran thousands of
regexes per string, against every string of every tool result. Replaced
with a cached word index — same three matching mechanisms, one
left-to-right pass. A real by-customer result (214 rows):
**104 s → 0.68 s.** The same index idea was applied to the outbound guard
(~140,000 regex searches per tool result → one pass). A cache-correctness
bug was fixed on the way: keying by `id(store)` could hand one store
another's index after address reuse — now a `WeakKeyDictionary`.

**Verified:** the full live session transcript (23,463 characters, 9
answers) contains **zero** tokens, canonical ids, or the words
masked / token / placeholder / identifier / verified match / canonical.

---

## 5–6. Answer format and errors

Answer format is enforced by prompt: direct answer → small table →
1–2 insights → `How calculated: <tables>, <period>, <filters> · Tally data
up to <date>`, in the language of the question, with one clarifying
question only when genuinely ambiguous.

The chat panel previously rendered markdown tables as literal `|` pipes.
It now renders tables, bullet lists and bold — dependency-free, handling
exactly the shapes the backend asks for.

Errors now carry a **category** instead of one flat sentence:
`ai_timeout` · `rate_limit` · `ai_unavailable` · `not_configured` ·
`data_unavailable` · `blocked` · `invalid_request` · `internal_error`.
Each carries a label, a plain explanation, and whether retrying could
help; the panel shows it with a **Retry** button (hidden when retrying
cannot help). Counts per category are recorded in telemetry.

---

## 7. Golden eval — 101/101

`reference/eval/questions.yaml` · runner
`agent_core/analytics_store/eval_runner.py`

**101 questions** (66 English, 25 Hinglish, 10 Hindi) across all three
fiscal years: sales, products, product groups, customers, suppliers,
purchases, receipts, payments, outstanding, payables, stock, GST,
returns, quotations, tenders, period comparisons, averages and counts.

Each case's SQL runs **through the same guarded tool the model uses**, and
the same answer is computed a **second time in pandas over the raw base
tables** — its own filtering, grouping and sign handling, never through
the views. The two must agree to within one paisa. A wrong join, a
flipped sign, a fiscal-year boundary off by a day, or a product group
resolved from the wrong column makes them disagree.

Expected values are **computed at run time, never written into the YAML** —
the earlier golden set (`test_phase_v3_golden_eval.py`) hardcoded numbers
and skips itself whenever a sync moves the data, which cannot be a suite
that passes 100% after every change.

```
PermaBot golden eval: 101/101 passed
  by language: en=66, hi=10, hinglish=25
```

**What it does not prove:** whether the model picks the right query for a
question. That needs a live call per question and belongs in §8.

Four real bugs were found by the eval itself while bringing it to 100%:
the cancelled-voucher contamination, the GST grain mismatch, a
non-deterministic tie-break, and a NULL product group.

---

## 8. Live verification

All eight questions re-run **through the real panel in Chrome**, logged in
as `test_qa` (activated for the check, password rotated, set back to
inactive — every toggle audited under `system (Priyanshu)`).

| # | Question | Result |
|---|---|---|
| 1 | Which company buys the most product? | TAMILNADU NEWSPRINT AND PAPERS LIMITED, ₹1,74,53,239, 74 invoices — table, insight, source line |
| 2 | mera kaun sa product sabse zyada bika…? | **Answered in Hinglish**: OMEGA 85 5KG, 5,690 KGS, bought most by HINDALCO — two tables |
| 3 | Top 5 customers this FY | Top 5 for FY 2026–27, flagged as a part-year |
| 4 | Top 5 products by value and by quantity | Two tables, **per-SKU**, with the unit-mixing caveat |
| 5 | Omega Magna sales year-wise | All three FYs, 2026–27 marked partial, quantity shown only in the dominant unit |
| 6 | Who are our top 5 suppliers? | ITW PP AND F KOREA LTD. ₹6,71,73,784 — with voucher counts |
| 7 | Kisne sabse zyada outstanding rakha hai? | **Hinglish**, JSW ENERGY LIMITED ₹79,44,168, with a prominent data-freshness warning |
| 8 | Compare Apr–Nov sales 2026 vs 2025 | ₹8.31 Cr vs ₹7.45 Cr, +11.5%, partial-period caveat |
| + | What is the GST reverse charge mechanism? | Labelled **"General information — not from Permaweld data"**, no business figures mixed in |

Screenshots captured for each. Question 2 also demonstrated conversational
context — it referred back to the previous answer unprompted.

---

## 9. Tests

- `tests/test_permabot_ask_anything.py` — **54 tests, 146 subtests**, all
  passing. Hermetic: a seeded fixture store in a temp directory, no
  network, no Claude call, no live service, nothing written to real data.
- Four **dead** regression guards repaired. Each had been failing for
  several phases and was therefore guarding nothing — confirmed by running
  them on an unmodified checkout:
  - `test_phase52_voice_2.py` — asserted `control_automation` was the only
    non-`get_` tool; false since Phase 72. Restated against
    `WRITE_CAPABLE_TOOL_NAMES`, which is the real mechanism.
  - `test_phase49_advanced_business_ai.py` — a frozen 14-name tool
    inventory from Phase 66. Replaced with the property that matters.
  - `test_phase84a_voice_navigation_safety.py` — carve-out list extended,
    with the reason for each entry.
- `DEFAULT_MAX_TOOL_CALLS` raised 6 → 12, and the Phase 49 guard that
  pinned it updated with the reasoning rather than deleted. A SQL-writing
  turn legitimately needs more calls than a fixed-tool turn.

**Pre-existing failures, not introduced here and not fixed here** (verified
identical on a clean checkout): `test_phase_v3_golden_eval.py` ×12 (the
old hardcoded eval, stale against current data),
`test_smart_phase9_alert_lifecycle.py` ×4 (email notification, unrelated),
`test_phase49 ... test_customer_360_for_one_name...` ×1,
`next-app/tests/voice-transcript-suggestions.test.tsx` ×1. The subset run
went from **21 failures to 17**.

---

## Known limitations, stated plainly

- **Outstanding data is stale at source.** `outstanding_data.xlsx` last
  refreshed successfully **29 Sep 2026**; since then the source file is
  not found. PermaBot says so prominently in every outstanding answer.
  This is a data-pipeline problem, outside this work.
- **Bill-wise and ledger-level outstanding differ**, and both are detail
  figures — Tally's own Balance Sheet line remains authoritative. Stated
  in the dictionary and in answers.
- **Purchase line items cover a minority of purchase vouchers** (a total
  built from them was 77% low). The dictionary warns against it in the
  strongest terms and the prompt repeats the warning.
- **GST is per voucher, never per line** in Tally. `v_sales_lines`
  exposes a clearly-named proportional allocation, exact only when every
  line on a voucher carries the same rate.
- **The eval tests the data layer, not the model's query choice.** §8 is
  the evidence for the latter, and it is a point-in-time check.
- `run_analytics_sql` is **md-only**, matching `query_metric`'s existing
  gate — it spans every business domain in one query.
