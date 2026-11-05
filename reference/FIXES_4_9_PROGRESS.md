# Fixes 4-9 — progress tracker

Read `reference/MASTER_V3_PROGRESS.md` first for full context (multi-company merge, the
2026-11-05 bill-wise outstanding digit-grouping correction, SPOT_CHECK_SHEET state).

**On resume: "Read reference/FIXES_4_9_PROGRESS.md and continue from the next step."**

Standing rules (all items): Tally stays READ-ONLY. Code calculates, AI only explains. Never
invent a number — report NOT_AVAILABLE honestly. Explicit `git add <file>` only, never `-A`.
Commit per item. Do NOT push. Do NOT start Part 3. Don't touch unrelated pre-existing
uncommitted work (the dashboard-3d-redesign branch's own in-progress files). Keep the
`TALLY_COMPANIES` guard and `DATA_SOURCE` rollback working throughout. Tally company
"Permaweld Private Limited 2025-2026" must stay open — if the guard fails at any point, stop
and tell the owner.

**Order (as instructed): 6 → 4 → 5 → 9 → 7 → 8.**

Pre-flight (2026-11-05): `is_tally_running()` True, configured companies
`['Permaweld Private Limited (from 1-Apr-24)', 'Permaweld Private Limited 2025-2026']`,
default `Permaweld Private Limited 2025-2026`, guard matched `Permaweld Private Limited
2025-2026`. Guard OK — proceeding.

## Checklist

- [x] Item 6 — Voice executor gap (verify first, quick) — DONE, commit `e7e2f38`
- [x] Item 4 — P&L parsing fix — DONE (xlsx update blocked by an OS file lock, see notes), commits `2e9007e`, `cf8befe`
- [x] Item 5 — Sales loader → Tally (behind DATA_SOURCE) — DONE, commit `5d18d90`
- [x] Item 9 — Merge the two Tally connectors — DONE (safe part only, rest reported), commit `070b34c`
- [x] Item 7 — Dev overlay issues + uppercase labels — DONE (uppercase fixed; dev overlay not visually verified, no browser), commit `0696eba`
- [x] Item 8 — Responsive check — DONE (code-level only, no browser), no commit needed (no fix made)
- [ ] Final report delivered (about to be sent to the owner now)

---

## Baseline (before any change this session)

To be filled in as each item starts (scoped pytest/vitest/tsc/eslint counts immediately
before that item's own changes, so "no new failures vs baseline" has a real number to
compare against).

Noted while verifying Item 6 (NOT fixed, out of scope, flagged for the owner): committed
`agent_core/llm/service.py` already imports from `agent_core/llm/context_resolution.py` and
`agent_core/llm/conversation_context.py` — both of which are completely untracked (`git ls-files`
confirms they've never been committed, in any branch). The repo's own commit history is already
missing files its own committed code depends on; this predates this session entirely (not
something any item here caused) and is unrelated to items 4-9, so left alone — flagging it here
so it doesn't get lost.

Pre-existing, unrelated-to-this-work test failures confirmed via baseline isolation (not
regressions from anything done in this file):
- `tests/test_phase52_voice_2.py::TestActionBoundaryRegressionGuard` (2 tests) — fails against
  pure HEAD with zero of my files touched; `agent_core/llm/tools.py` (fully committed, I never
  touch it) already registers `record_payment_received`/`generate_quotation_pdf`/etc. as
  non-`get_`-prefixed tool names, which this guard test's own assertion doesn't account for.

---

## Item 6 — Voice executor gap

**Status: DONE.** Commit `e7e2f38`.

**Finding**: `_stream_events()` (voice streaming, `fastapi_service/routers/ai_chat.py`) offered
`get_daily_briefing`/`get_financial_summary`/`get_latest_invoice_for_customer`/
`get_latest_quotation_for_customer` to Claude (via the already-committed `TOOL_SCHEMAS`) but had
no executor for any of them — a real `UNKNOWN_TOOL` gap on a voice turn. A comment already
present in the committed file explained why: the 4 executor implementations existed only in this
session's pre-existing uncommitted working tree (alongside unrelated work: the write-capable
`record_payment_received` tool, and `ui_action`/`_context_update` backfills onto 4 *other*,
already-working tools).

**What was committed**: exactly the 4 named executors + their shared `_latest_matching_record`
helper, plus the small purely-additive `ACTION_PARAM_SCHEMA` entries in `agent_core/llm/actions.py`
one of them depends on (`OPEN_COMMAND_CENTER` etc.) — built by diffing a hand-assembled target
(git HEAD + only these additions) against HEAD, verified `py_compile`-clean, staged via a
temporary file swap + `git add` + commit, then the full original uncommitted working-tree content
(`record_payment_received`, the 4 backfills, `ai_chat()`'s own text-path wiring) was restored
on top — confirmed via `git diff` that the remaining uncommitted diff is exactly, only, that
excluded material. Voice's `extra_tool_executors` dict now includes all 4; `record_payment_received`
stays excluded (write-capable; voice is read-only by design via `tool_schemas_for_channel()`
regardless of this dict's contents).

**Verified live**: direct call to `_tool_get_daily_briefing({}, "md")` → `status: OBSERVED`,
real data-as-of (`most_recent_sales_day`: 2026-06-10, correctly flagged 148 days stale). Full
real streaming call `ask_business_question_stream("aaj ka business summary", "md", ..., voice_language="hinglish")`
with ONLY the 4 target executors supplied → `tool_calls: [{"tool_name": "get_daily_briefing",
"status": "executed", ...}]`, `status: "ok"`, zero `UNKNOWN_TOOL` events, final answer explicitly
states "10 June 2026" and "148 din purana data hai" (states the data date, in Hinglish, matching
the voice channel).

**Not done** (correctly out of scope, left exactly as found, uncommitted): `record_payment_received`
(Phase 73B, write-capable); the `ui_action`/`_context_update` backfills onto
`get_recommendations`/`get_collection_intelligence`/`get_quotation_by_reference`/
`get_invoice_by_reference`; `ai_chat()`'s (text, non-streaming) own dict still lacks these 4 tools
too (pre-existing gap, same root cause, not touched — item 6 named the *voice streaming* path
specifically).

**Regression test** ("offered ⊆ executable" for voice) — DONE, commit `e3eaf0d`.
`tests/test_phase52_voice_2.py::TestVoiceOfferedToolsAreExecutable` reads `_stream_events()`'s own
source for its `extra_tool_executors` keys (no clean way to call it directly without a full
request body) and asserts every name `tool_schemas_for_channel("voice")` offers is in the union
of that set and `AGENT_CORE_TOOL_EXECUTORS`. Passes now; would have failed before this item's fix.

**Services restarted (Rule 12)**: killed 2 duplicate uvicorn PIDs (28008, 20408) and 4 stale/
duplicate Express node PIDs (3 zombie nodemon instances + one leftover `dist/index.js` instance
dating back to an earlier point in this project's session history) — confirmed both ports fully
released before restarting. Fresh FastAPI (new real PID 20772, `Get-CimInstance`-confirmed) and
fresh Express (new real PID 1908, exactly one process now) both health-check 200.

**Final live verification through the real, restarted stack** (Express → FastAPI → Claude):
`POST /api/ai/chat/stream` (not `/api/ai/stream` — corrected after a 404) with
`{"message": "aaj ka business summary", "role": "md", "voiceLanguage": "hinglish"}` and a freshly
minted JWT → `tool_calls: [{"tool_name": "get_daily_briefing", "status": "executed"}]`,
`status: "ok"`, answer: "most recent recorded sales were on 10 June 2026 ... 148 days old",
`speech_text` in Hindi/Devanagari also stating the same date. Zero UNKNOWN_TOOL. This is the
exact test case requested, run against the live restarted services, not a direct function call.

---

## Item 4 — P&L parsing fix

**Status: DONE.** Commits `2e9007e` (parser fix + tests), `cf8befe` (SPOT_CHECK_SHEET.md).

**Real schema confirmed live**, company 2, two periods: flat `DSPACCNAME`/`PLAMT` sibling
sequence; `PLSUBAMT` non-blank = detail line of the nearest preceding top-level category;
category's own `BSMAINAMT` (blank = a real reported zero, e.g. "Tax Expenses") is its total.
Rewrote `tally_mcp.py::get_profit_loss()` to this shape. `gross_profit`/`net_profit` are Tally's
own category totals summed the way Tally's own report structures them (Gross = Sales + Cost of
Sales; Net = Gross + Indirect Income + Indirect Expenses + Tax) — never a separately invented
calculation — and are `None` (never `0`) when the categories needed aren't present. Bare empty
envelope → `"unavailable"`, never a fabricated zero. 6 new tests, real-shaped fixture (figures
scaled down from the real captured response — shape only, no secrets/PII).

**Numbers** (Tally's own figures, company 2):

| Period | Sales | Cost of Sales | Gross Profit | Indirect Income | Indirect Expenses | Net Profit |
|---|---|---|---|---|---|---|
| FY 2025-26 (full year) | ₹8,80,28,460.29 | ₹-4,69,41,201.21 | ₹4,10,87,259.08 | ₹28,28,393.36 | ₹-4,07,91,266.30 | ₹31,24,386.14 |
| FY 2026-27 YTD (Apr–9 Oct 2026, PARTIAL) | ₹5,79,10,712.99 | ₹-1,84,26,696.99 | ₹3,94,84,016.00 | ₹2,51,643.43 | ₹-1,42,73,521.71 | ₹2,54,62,137.72 |

**Observation flagged, not resolved**: FY2025-26's P&L "Sales Accounts" (₹8,80,28,460.29) differs
from Section 4's GST-exclusive voucher-derived sales (₹8,89,80,250.14) by ≈₹9.5L — two different,
both-real computation methods (ledger-group balance vs. per-voucher GST subtraction), not expected
to reconcile exactly. For the accountant, not picked a winner on.

**Same bug class checked elsewhere in `tally_mcp.py`, per this item's explicit ask**:
`get_ledger_balance()` is ALSO broken — confirmed live, the "Ledger"/`OPENINGBALANCE` report
request actually returns ledger master/config data (GSTIN, TDS settings, rounding method), not a
balance at all — a deeper problem than wrong tag names, already self-flagged as unverified in the
pre-existing code. **Not fixed** (out of this item's explicit scope — P&L only — and needs its own
investigation into the correct report/STATICVARIABLES shape for a date-ranged ledger balance).

**Bundled, with disclosure** (same pattern as TASK A's `utils/tally_connector.py` bundling):
`tally_mcp.py` already carried substantial pre-existing, fully-tested, uncommitted fixes for the
exact same bug class — `get_sales_register`/`get_purchase_register` (wrong ledger-entries tag),
`get_stock_summary` (wrong shape), `get_outstanding_bills` (empty-envelope handling), the shared
`_sanitize_xml()` helper — tally_mcp.py's own long-overdue counterpart to utils/tally_connector.py's
already-committed version of the identical "Complete TallyPrime Data Extraction phase" fixes.
`test_phase104_tally_mcp_fixes.py` already covered and passed all of them (confirmed: 20/20 passing
including my 6 new ones) before this commit. Could not be cleanly separated (same functions/shared
helpers my own parser also uses) — committed together, fully disclosed in the commit message.

**Known, unresolved blocker**: `reference/SPOT_CHECK_SHEET.xlsx` is held by a persistent OS-level
file lock (`PermissionError`/`WinError 5`, survived 5 retries + an atomic-rename attempt + a direct
overwrite attempt) — something on this machine (likely Excel or a sync client) has the file open.
The correctly-updated version (with the new P&L rows, renumbered) is sitting at
`<scratchpad>/SPOT_CHECK_SHEET_with_PL.xlsx`, ready to copy over `reference/SPOT_CHECK_SHEET.xlsx`
the moment the lock clears. `reference/SPOT_CHECK_SHEET.md` (the git-tracked, authoritative copy)
IS already updated and committed.

**Verification**: `tests/test_phase104_tally_mcp_fixes.py` (20/20), `test_phase100_tally_readonly_
connection.py` + `test_phase_v3_company_guard.py` + `test_tally_ai_agent.py` +
`test_tally_intelligence_layer.py` (136/136) — no new failures.

**Services restarted (Rule 12)**: found yet another duplicate uvicorn PID (15188, alongside the
previous item's 20772) plus the previous item's Express PID (1908) — killed all 3, confirmed
8000 released (Express's :4000/health briefly still answered 200 with no matching node process
visible to `Get-CimInstance`, the same PowerShell/Bash process-view mismatch seen earlier this
session — resolved by just starting fresh anyway and re-verifying by behavior, not by PID).
Fresh FastAPI (new PID 7728) + fresh Express, both health-check 200. Live-verified
`get_profit_loss()` through the restarted process: FY2026-27 YTD net_profit `25462137.72` —
matches the direct-call figure exactly.

---

## Item 5 — Sales loader → Tally (behind DATA_SOURCE)

**Status: DONE.** Commit `5d18d90`.

**Design**: `load_all_years()`/`load_register_by_year(year)`/`get_available_years()` now build
from `sales_detail` (one row per real Tally inventory line) whenever Tally has any — same column
names as the Excel path (`date`, `client_name`, `voucher_no`, `gross_total`, `quantity`, `rate`,
`value`, `product`, `product_category`, `year`, `narration`, `state`, `salesperson`), so the 17+
existing callers need no change. `gross_total` reuses the EXACT GST-exclusive figure the Data
Accuracy Agent already computes (`_gst_exclusive_amount_by_voucher()`), attached to each voucher's
first line only — the same "only first row keeps the total" convention the Excel path already
uses, so `.sum()` is never double-counted. Falls back to the original Excel + "New Entries" logic,
byte-identical, whenever Tally has no `sales_detail` at all — **this is the DATA_SOURCE rollback**,
explicitly verified (mocked Tally unavailable → exact pre-switch Excel totals, e.g.
`331,692,173.37` across all years, unchanged).

**Fields Tally doesn't have** — `salesperson`, and the Excel-only manual
OMEGA/MAGNA/TLV/CTRL/.../per-invoice category-revenue columns ("custom categories") — are
None/absent on the Tally path, never invented or filled. `product_category` IS computed: the SAME
`_derive_product_category()` keyword classifier the Excel path already uses, applied to Tally's
own real item names (not a new/different categorization).

**Real regression caught and fixed by the existing test suite**: switching to Tally-only would
make a sale entered via `POST /data-entry/sales` or the Excel import invisible everywhere until
the next Tally sync (`test_phase98_sales_dispatch_excel_import.py` failed, exactly as it should
have). Added `_merge_with_new_entries()` — appends those rows, deduped by `voucher_no` against
Tally once a voucher is actually synced (never double-counted). Re-ran: 31/31 passing.

**`check_sales()` kept Excel-only, on purpose**: that check exists specifically to compare the
app's Excel figure against Tally's — now calls the new `_load_all_years_from_excel()` directly
instead of the now-switched `load_all_years()`, so it never silently starts comparing Tally
against itself (same precedent as `check_outstanding()` calling `smart_accounts.load_outstanding()`
directly). 10 existing tests in `test_phase_v3_data_accuracy.py` patched the old function name to
control this input and needed their patch target renamed to match — not a behavior change, the
tests were asserting on `check_sales()`'s real comparison logic throughout. Re-ran: 19/19 passing.

**Badge fixed**: `tool_get_sales_intelligence`'s `data_freshness` now shows the real Tally
data-as-of date via a new `_sales_freshness()` helper (same pattern as the already-fixed
`_outstanding_freshness()`) instead of `sales_data.xlsx`'s misleading file-mtime. Live-verified:
`{"source_id": "tally_sales", "status": "TALLY", "tally_data_as_of": "2026-10-09"}`.

### Every caller surveyed (per the task's explicit ask) — how it behaves now

| Caller | Fields used | Behavior now |
|---|---|---|
| `agent_core/data_accuracy/service.py::check_sales()` | all | Kept Excel-only deliberately (see above) |
| `agent_core/agents/_shared_sales_data.py` (feeds SalesIntelligenceAgent, BusinessMonitoringAgent's sales_risk, daily briefing) | date, client_name, gross_total/value, product_category | Live-verified: real figures, exact match to previously-verified totals, no crash |
| `fastapi_service/routers/data_entry.py` | client_name only (its own `salesperson` refs are the entry FORM's input field, a write path, unrelated) | Unaffected |
| `fastapi_service/services/sales_excel_import.py` | calls `load_new_entries()` directly (untouched), a write path | Unaffected; its rows now correctly merge in via `_merge_with_new_entries()` |
| `agent_core/pattern_intelligence/business_patterns.py` (`business_sales_trend`, `top_products`) | date, gross_total, product | Guarded (`if ... not in df.columns`), no crash — verified by code read, not live-run (known-slow "real store" suite, 30-40min, skipped per standing guidance) |
| `agent_core/daily_reporting/report_engine.py::_load_today_invoices` | date, gross_total | Live-verified: real total for a real date |
| `agent_core/customer_identity/population.py::_sales_names` | client_name only | Guarded, verified by code read |
| `agent_core/customer_history/timeline.py::_sales_events` | date, client_name, gross_total, voucher_no, product, quantity | Guarded, verified by code read; hardcodes `"source": "sales_data.xlsx"` — now occasionally inaccurate (flagged below, not fixed) |
| `fastapi_service/routers/search.py` | client_name, product, narration, voucher_no, gross_total — all guarded per-column | Verified by code read |
| `fastapi_service/routers/overview.py`, `client.py` | same `load_register_by_year`/`get_available_years` pattern as `sales.py` (live-tested) | Not individually live-run; same shape, same guards |
| `agents/orchestrator.py` (salesperson-performance insight) | `if "salesperson" in df.columns:` then `groupby("salesperson")` | Column IS present (value None) → `groupby` on all-None → empty result → existing `"N/A"` fallback fires. Verified directly in pandas: no crash. (Possibly a secondary/legacy pathway per the earlier AGENTS_INVENTORY.md finding — reachability not re-audited this pass.) |
| `voice_assistant.py`, `fastapi_service/routers/predictions.py`, `analytics.py` | same load pattern | `predictions.py`'s load verified live (391 real rows); others not individually live-run, same guards |
| `fastapi_service/routers/sales.py` (`years`, `overview`) | years, gross_total, client_name, product | **Live-verified end-to-end**: `total_revenue` matched the independently-verified FY2026-27 YTD figure (₹5,87,21,920.19) to the rupee; `product_mix` now shows real Tally item names (an improvement, not just parity) |

### Known, unfixed minor finding (not a crash)
`customer_history/timeline.py`, `pattern_intelligence/business_patterns.py` and
`customer_patterns.py` hardcode `"source": "sales_data.xlsx"` / `source_categories: [...
"sales_data.xlsx"]` in their own output regardless of which source actually answered — now
occasionally inaccurate once Tally is active. Not fixed under this item (3+ more files, a
separate small cleanup, not required for "no crashes").

**Pre-existing, unrelated finding surfaced during this item's regression sweep** (not caused by
anything here — confirmed by checking the file's own dependency chain, none of which I touched):
`tests/test_phase31_tally_customer_history_linkage.py::test_outstanding_record_becomes_an_
outstanding_observation_event` fails even in isolation (`COMPANY_MISMATCH` instead of `OK`) —
looks like a gap in that test's own env-var isolation against the real, now-multi-company
`TALLY_COMPANIES` config. Also pre-existing: `test_phase50_ai_optimization.py::test_tool_
allowlist_unchanged` expects `len(TOOL_ROLE_REQUIREMENTS) == 14`; it's actually 27 — stale from
several already-committed earlier phases (60/63/64/65/66) that each added tools without updating
this guard's hardcoded count. `agent_core/llm/tools.py` had zero diff before this item's one new
function, confirming neither is caused by this work.

**Verification**: full regression — 385 passed, 231 subtests passed, 1 pre-existing unrelated
failure (same TOOL_ROLE_REQUIREMENTS count). DATA_SOURCE rollback explicitly re-verified.

---

## Item 9 — Merge the two Tally connectors

**Plan (written first, per the task's explicit instruction), before any code change.**

### Every function in both modules

**`utils/tally_connector.py`** (powers the LIVE, primary, continuously-active pipeline —
`agent_core/tally_history/*` ingestion/sync/analytics, mounted via `fastapi_service/routers/
tally_connect.py`; imported by `agent_core/data_accuracy/service.py`, `agent_core/tally_history/
{business_unit_classification,ingestion,keys,master_sync,non_customer_ledgers,normalize,
outstanding_rollup,voucher_detail_ingestion}.py`):
`_load_config`, `save_config`, `_get_url`, `is_tally_running`, `_post`, `_send_raw`,
`capture_raw_response_for_diagnostics`, `_strip_raw_invalid_xml_chars`, `_is_valid_xml_char`,
`_strip_invalid_xml_char_refs`, `get_current_config`, `get_company_name`, `_fetch_collection_rows`,
`fetch_companies_live`, `fetch_groups_live`, `fetch_voucher_types_live`, `fetch_stock_groups_live`,
`fetch_stock_categories_live`, `fetch_units_live`, `fetch_godowns_live`, `fetch_cost_centres_live`,
`fetch_cost_categories_live`, `fetch_currencies_live`, `fetch_tax_units_live`,
`fetch_ledger_masters_live`, `fetch_stock_item_masters_live`,
`fetch_stock_item_current_balances_live`, `_build_sales_register_xml`,
`_clamp_vouchers_to_date_range`, `fetch_sales_live`, `fetch_purchases_live`,
`_fetch_voucher_type_live`, `fetch_receipts_live`, `fetch_payments_live`, `fetch_journal_live`,
`fetch_contra_live`, `fetch_sales_returns_live`, `fetch_purchase_returns_live`, `fetch_stock_live`,
`fetch_outstanding_live`, `fetch_voucher_register_detail_live`, `_clamp_detail_rows_to_date_range`,
`_parse_voucher_details`, `_parse_vouchers`, `_parse_stock`, `_parse_outstanding`, `_safe_float`,
`sync_all_from_tally`.

**`tally_mcp.py`** (powers `tally_agent.py` — a SEPARATE, standalone Claude-tool-use mini-agent,
registered via `agent_core/adapters/tally_agent_adapter.py` + `agent_core/integrations/
registration.py`, tested by `test_tally_ai_agent.py`; `fastapi_service/routers/tally.py` uses only
`tally_mcp.is_connected()` — its real `/sales`/`/stock`/`/outstanding`/`/purchases`/`/overview`
data endpoints read a manually-exported Excel file, NOT this module):
`_get_url`, `_post_xml`, `_safe_float`, `_fmt_date`, `is_connected`, `_sanitize_xml`,
`_voucher_amount`, `get_sales_register`, `get_outstanding_bills`, `get_stock_summary`,
`get_purchase_register`, `get_ledger_balance`, `get_profit_loss`, `execute_tool` (+ `TOOLS` schema
list).

### Callers (confirmed via grep, not guessed)
- `utils/tally_connector.py`: 10 importers, all inside `agent_core/tally_history/*` +
  `agent_core/data_accuracy/service.py` + `fastapi_service/routers/tally_connect.py` — the full
  historical-sync/analytics pipeline this entire MASTER TASK v3 has been built on.
- `tally_mcp.py`: 2 importers — `tally_agent.py` (uses `TOOLS`/`execute_tool`/`is_connected`
  directly) and `fastapi_service/routers/tally.py` (uses only `is_connected()`).

### Real duplication found (not just similar names)
1. **`_get_url`/config loading** — both read the exact same `data/tally_config.json`
   (`CONFIG_FILE` constant identical in both files) with the same host/port/`http://` defaulting
   logic, via two independently-written implementations.
2. **`_safe_float`** — same purpose, ALREADY DRIFTED: `tally_mcp`'s strips spaces too
   (`.replace(" ","")`), `tally_connector`'s doesn't — a value like `"1 234.56"` parses correctly
   in one module and silently becomes `0.0` in the other. A real, if minor, inconsistency.
3. **XML sanitization** — `tally_mcp._sanitize_xml()` and `tally_connector`'s
   `_strip_invalid_xml_char_refs()` + `_strip_raw_invalid_xml_chars()` (chained in `_post()`) are
   the IDENTICAL algorithm (same two regexes, same valid-codepoint ranges, same two-step order) —
   just packaged as one combined function vs. two separate ones. Textbook duplicate logic.
4. **Company injection** — NOT duplicated: both already call the SAME shared
   `utils.tally_company.inject_current_company()` from their own single HTTP chokepoint
   (`_post`/`_post_xml` respectively) — this part was already done right.

### Real, NOT-safely-mergeable differences (same report, different shape, different callers)
`get_outstanding_bills()` (tally_mcp: returns a list of bill dicts with a computed `risk`
category, for one-off AI-agent answers) vs `fetch_outstanding_live()` (tally_connector: returns a
raw DataFrame for bulk historical ingestion) — same Tally report, deliberately different return
shapes for deliberately different callers. Same relationship for sales/purchase/stock b/w
`get_sales_register`/`get_purchase_register`/`get_stock_summary` vs
`fetch_sales_live`/`fetch_purchases_live`/`fetch_stock_live`. Merging these would mean either
changing `tally_agent.py`'s AI-facing response shape or changing the historical-ingestion
pipeline's DataFrame contract — real behavior change for either of two independently-tested,
independently-reachable pathways, not a safe refactor.

### Decision: consolidate the genuinely-duplicate LOW-LEVEL helpers only; leave the rest
Per the task's own explicit allowance ("if risky, do the safe part and report the rest"): merging
the fetch/parse layer risks the LIVE, high-stakes historical pipeline (10 real callers, the
foundation of this entire master task) for the sake of a SEPARATE, lower-traffic agent pathway —
not a safe trade. The config/`_safe_float`/XML-sanitization duplication, however, IS safely
mergeable: pure, stateless, already-identical-or-near-identical utility functions, each file's
own public names kept as thin wrappers (tests reference them directly by name in both modules —
`test_phase100_tally_readonly_connection.py`, `test_phase104_tally_mcp_fixes.py`,
`test_probe_a_raw_capture.py`), so no caller in either file changes.

**Baseline before this change**: `test_phase100_tally_readonly_connection.py` +
`test_phase104_tally_mcp_fixes.py` + `test_probe_a_raw_capture.py` → 47/47 passing.

### Executed: the safe part (commit `070b34c`)
New `utils/tally_xml_utils.py` — one shared `get_url()`/`safe_float()`/`sanitize_xml()`/
`strip_invalid_xml_char_refs()`/`strip_raw_invalid_xml_chars()`/`is_valid_xml_char()`. Both
modules' own function names kept as thin wrappers (no caller in either file changes). Fixed the
real `_safe_float` space-stripping drift by using the strictly-more-capable version everywhere.

Caught and fixed one real regression from my own edit before committing: removing tally_mcp.py's
`import re as _re` (dead after the sanitization wrapper) broke an unrelated third use of that
alias inside `get_stock_summary()`'s own quantity parsing — added a plain `import re`, fixed that
call site, re-verified.

**Verification**: baseline 47/47 (unchanged), broader Tally regression 192/192, live sanity check
against the real running Tally (both modules' `_get_url`/`_safe_float`/`is_connected` all correct).

**Not done, reported per the explicit "if risky" allowance**: merging the higher-level fetch/
parse/report functions (`get_sales_register` vs `fetch_sales_live`, `get_outstanding_bills` vs
`fetch_outstanding_live`, `get_stock_summary` vs `fetch_stock_live`, `get_purchase_register` vs
`fetch_purchases_live`). See the plan above for why: same Tally report, legitimately different
return shapes for two independently-tested, independently-reachable pathways (the live historical
pipeline with 10 real callers vs. `tally_agent.py`'s standalone mini-agent with 2) — not a safe
trade in one pass.

## Item 7 — Dev overlay issues + uppercase labels

**Status: DONE (uppercase part); dev overlay NOT visually verified (browser tool not connected).**
Commit `0696eba`.

**Uppercase labels — fixed.** Checked the design reference (`reference/tally-ai-dashboard.html`):
zero `text-transform: uppercase` rules anywhere — labels use letter-spacing only. Found 33 files
with the literal word "uppercase"; 2 were already-fixed (comments only, from an earlier live-review
pass); removed the Tailwind `uppercase` class from the remaining 31 (118 occurrences) — pure CSS
removal, the underlying text was already correctly cased in nearly every case.

**Real finding from this sweep**: removing the CSS uncovered 2 genuine "developer-text leak" cases
where a label rendered a RAW backend key (e.g. `"app_excel"`, `"needs_decision"`) that only looked
intentional because the CSS forced it to caps regardless of casing — `data-accuracy/page.tsx` and
`learning-intelligence/page.tsx`. Added small local `humanizeKey()`/`humanizeStatus()` helpers
(snake_case → sentence case) at those 2 real call sites. Also capitalized 3 hardcoded lowercase
literals ("predictions"/"alerts"/"snapshots") in learning-intelligence for consistency with their
Title-Case siblings. Checked every other dynamic `{label}`/`{title}` prop's callers — all pass
already-correctly-cased literal strings, no further leaks found.

**Dev overlay — NOT done.** Browser tool not connected this session (same limitation as earlier).
Could not reproduce or verify the "was 28" issue count. Did a code-level audit instead:
- `tsc --noEmit`: clean, whole app.
- Full-app `eslint` (`eslint-config-next/core-web-vitals` — covers `react/jsx-key`,
  `react-hooks/rules-of-hooks`, `@next/next/no-img-element`): zero errors, zero warnings, with and
  without `--quiet`, across the entire `app/`+`components/` tree.
- Checked for classic hydration-mismatch patterns: `Math.random()`/`Date.now()` in render (only
  hit found was inside an event handler, not render — no risk); `typeof window` branching (one
  lazy-initializer candidate in `components/motion/tilt-3d.tsx` only gates event-handler behavior,
  never conditional JSX output — confirmed by reading the full component — so no real mismatch).

**Verification**: `tsc`/`eslint` clean. Full Next.js vitest suite: 11 "failures" in the full
100-file run, ALL confirmed to be timeout/resource-contention flakiness (every one re-run clean
in a smaller batch or alone) except `voice-command-matcher.test.ts`/`voice-transcript-suggestions.
test.tsx` — the same 2 pre-existing, unrelated failures already documented earlier this session.

**Caught mid-item, before committing**: two entirely new, untracked files
(`components/stock/dispatch-ledger-panel.tsx`, `sales-import-panel.tsx`, 541 lines combined, never
written by me, never committed in any branch) turned up STAGED in the git index when preparing
this commit — not present in any of my earlier commits today (confirmed by auditing every prior
commit's file list), so something outside this session staged them during this session. Unstaged
them before committing; they remain exactly as found (untracked, unstaged) for the owner.

## Item 8 — Responsive check

**Status: DONE at code level. NOT visually verified — browser tool not connected this session**
(same limitation as Item 7). Screenshot widths 390px/768px/1280px/1920px were NOT captured;
nothing here should be read as a visual confirmation.

**Pages reviewed** (code-level): `/dashboard`, `/sales-intelligence`, `/stock-intelligence`,
`/data-accuracy`, `/quotation-followup` (interpreted as representative desk pages — no literal
"Desk 1-4" page naming exists in this app; roles are `desk1`-`desk4`, pages are named by function),
and the JARVIS panel (`components/voice/voice-assistant.tsx`).

**≥1440px docked panel**: already correctly implemented in an earlier, already-completed phase
("MASTER TASK v2, Part B", confirmed by reading the code directly) — a custom `min-[1440px]:`
breakpoint shows the JARVIS panel docked as a fixed `aside` (380px wide) instead of a Dialog
overlay, with the dashboard page reserving a matching `min-[1440px]:pr-[404px]` gutter so the two
can never disagree. Read in full; sound, no issue found.

**Data tables**: checked every touched table component for a horizontal-overflow wrapper —
`customer-intelligence-table.tsx`, `stock-reconciliation-table.tsx`, `data-accuracy/page.tsx`
(x2), `sales-intelligence/page.tsx` (x2) all wrap in `overflow-x-auto`; `product-stock-table.tsx`
uses `overflow-auto` (covers both axes, including horizontal) on a height-capped container —
initially flagged as a possible gap, then confirmed NOT broken on closer read.

**Grids**: `/dashboard` and the 4 reviewed pages all use responsive `sm:grid-cols-N`/
`md:grid-cols-N` breakpoints for their multi-column layouts. One exception found:
`quotation-followup/page.tsx`'s follow-up-task dialog has a bare `grid-cols-2` (two `Input`
fields) with no responsive collapse — at 390px this narrows each input to roughly 160px inside
the dialog. **Not fixed**: `Input` is a flexible-width form control, not fixed-pixel content, so
this narrows rather than overflows/breaks — a real UX judgment call ("cramped" vs. "broken") that
cannot be made responsibly without seeing it, and the task says fix real breakages only. Flagged
for the owner's own visual check rather than changed blind.

**Fixed-pixel widths**: grepped `/dashboard` for bare `w-[...]` classes without a responsive
modifier — none found (every fixed-width usage already has a breakpoint variant).

**No fix made, no commit** — this item is a verification/report item under these constraints;
nothing included here is already covered by Item 7's unrelated uppercase-removal commit.
