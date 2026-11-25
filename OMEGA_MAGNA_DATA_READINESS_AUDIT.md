# Omega/Magna Data Readiness Audit

**Phase:** Pre-import readiness audit — READ-ONLY. No code, configuration, business data, scheduled task, or permission was modified while producing this report. No service was restarted. Nothing was committed.

**Date:** 2026-10-11

**Scope:** Determine whether the existing Permaweld AI architecture can support a new Omega/Magna product line/customer dataset, and exactly how — before any data is imported.

---

## 1. Current Architecture and Reusable Components

### 1.1 The AI business-query engine (how a question becomes a grounded answer)

Three layers, already proven across 25 live tools (`agent_core/llm/tools.py:41-67`, `TOOL_ROLE_REQUIREMENTS`):

1. **Tool Registry + RBAC** (`agent_core/llm/tools.py`) — every tool Claude may call is listed once in `TOOL_ROLE_REQUIREMENTS` (name → allowed roles) and once in `TOOL_SCHEMAS` (name, description, JSON input schema). `is_tool_allowed(tool_name, role)` (`tools.py:72-74`) is checked **before** any executor runs, inside the bounded tool-calling loop in `agent_core/llm/client.py::run_chat()` (`client.py:223-226`). A tool's own executor function is a thin, read-only wrapper around an **existing** service — the docstring at `tools.py:1-27` states this is a hard rule, not a convention.
2. **Action Registry** (`agent_core/llm/actions.py`) — a tool may attach one `ui_action` to its payload (`build_ui_action(type, params)`), validated against an exact-key-match schema, re-validated independently in `client.py` and again in the frontend (`next-app/lib/actions/action-registry.ts`). 17 action types exist today (`OPEN_CUSTOMER`, `OPEN_INVOICE`, `OPEN_QUOTATION`, `OPEN_OUTSTANDING`, `OPEN_SALES`, `OPEN_STOCK`, `GENERATE_*_PDF`, etc.).
3. **Structured conversation context** (`agent_core/llm/conversation_context.py`, added Phase 83B) — a lightweight, in-memory, per-`(username, conversation_id)` store of `active_customer`/`active_document`, updated via an additive `_context_update` key a tool may attach to its payload (popped before the data ever reaches Claude — `client.py`, mirrors the `ui_action` pop pattern exactly).

**How a new Omega/Magna tool plugs in** (zero changes to the three mechanisms above):
- Add `"get_omega_magna_x": (<roles>,)` to `TOOL_ROLE_REQUIREMENTS` and a matching entry to `TOOL_SCHEMAS` (`agent_core/llm/tools.py`).
- Write a thin executor function. If it only needs `agent_core` data, it lives in `tools.py` itself and is registered in `AGENT_CORE_TOOL_EXECUTORS` (`tools.py:987-1004`). If it needs a `fastapi_service`-layer import (e.g. a cache helper, a FastAPI router's own loader), it must live in `fastapi_service/routers/ai_chat.py` instead and be merged in via `extra_tool_executors` (`ai_chat.py:730-742`) — this split is enforced by a real guard test, `tests/test_phase42_claude_reasoning_layer.py::test_tools_module_never_imports_raw_data_access_libraries`, which fails the whole suite if `tools.py` ever imports `pandas`, `sqlite3`, `openpyxl`, or a literal `"data/"` path.
- If the tool resolves a real record a follow-up could reference, attach a `ui_action` (reuse an existing type if the destination page already exists; only add a new flat `OPEN_*`/`GENERATE_*_PDF` type if genuinely new) and, if it resolves a customer or document, a `_context_update`.

This mechanism is domain-agnostic — it has already absorbed 11 phases of additions (71-83B) without any structural change. **No new model is needed for Omega/Magna; the same registry accepts it.**

### 1.2 Reusable domain services (the actual calculations, independent of the AI layer)

| Domain | Real implementation | Maturity |
|---|---|---|
| Customer identity | `agent_core/customer_identity/{matcher,store,models}.py` | Mature, product-line-agnostic (see §2.2) |
| Customer 360 / sales history | `agent_core/customer_identity/customer_360.py`, `agent_core/customer_history/profile.py` | Mature, built on the real sales register |
| Sales intelligence (business-wide + per-product) | `agent_core/agents/sales_intelligence_agent.py`, `agent_core/agents/_shared_sales_data.py` | Mature for revenue/trend; no contribution-% output (see §2) |
| Sales period comparison / drivers | `agent_core/business_performance/{period_comparison,driver_analysis}.py` | Mature for revenue delta; not a point-in-time contribution breakdown |
| Outstanding / collection | `agent_core/outstanding_intelligence/outstanding_intelligence_service.py`, `fastapi_service/services/collection_intelligence_service.py` | Mature |
| Stock / inventory | `agent_core/stock_intelligence/stock_intelligence_service.py`, `agent_core/agents/inventory_agent.py`, `agent_core/agents/_shared_inventory_data.py` | Mature for qty/movement; weak for valuation (see §2) |
| Costing / landed cost | **None found anywhere in the repository** | Not implemented (see §2) |
| Reporting (PDF) | `utils/pdf_generator.py::PermaweldPDFGenerator` — `generate_full_report`, `generate_client_report`, `generate_monthly_report`, `generate_stock_report`, `generate_dispatch_report`, `generate_billing_report` (lines 341, 552, 660, 762, 1062, 1199) | Mature, all already live and md-only via `fastapi_service/routers/reports.py` |
| Forecasting | `agent_core/agents/forecasting_agent.py` — `CAPABILITIES = {SALES_FORECAST, DEMAND_FORECAST, INVENTORY_FORECAST, TREND_PROJECTION}` (line 30) | Built, but the demand figure is an explicitly-labeled fixed formula, not real velocity (see §2) |
| Tally ingestion (historical) | `agent_core/tally_history/{normalize,ingestion}.py` | Mature, the best template for a new data-source import (see §6) |
| Tally live connectivity | `utils/tally_connector.py`, `fastapi_service/routers/tally_connect.py` | Built and real, **not currently connected** (see §4) |

---

## 2. Capability Status

| # | Capability | Status | Evidence |
|---|---|---|---|
| 1 | **Product-wise and customer-wise sales contribution** | **Partially implemented** | Real per-product and per-customer revenue aggregation exists and is exercised (`sales_intelligence_agent.py::_product_trends`, line 256-325; `driver_analysis.py::_customer_year_breakdown`, line 38-76) — but these report **period-over-period revenue change**, not a ranked "% of total sales" contribution table. A true "% of total" calculation exists for exactly the **single top** client/category only, as a risk-threshold alert, not a full breakdown: `agent_core/agents/_shared_sales_data.py::compute_concentration_risk()` (lines 54-99) computes `top_pct = by_client.max() / total * 100` but returns only the #1 entry, only when it exceeds a 30%/60% threshold. No tool/function returns every customer's or every product's % share of total sales. Tested: `tests/test_phase4_agents.py` covers `compute_concentration_risk`; `tests/test_phase60_business_performance.py` + `tests/test_phase37_business_intelligence.py` cover driver/trend analysis — but no test asserts a full ranked contribution-% table because none exists. |
| 2 | **Batch-wise import and landed cost** | **Not implemented** | Repo-wide case-insensitive search for `landed.cost`, `landed_cost`, `unit_cost`, `cost_price`, `costing`, `batch.wise`, `batch_no`, `batch_number` across every `.py`/`.ts`/`.tsx` file (excluding `node_modules`/`.venv`/`.next`) returned **zero matches**. No invoice, quotation, or stock record anywhere carries a batch number or a landed-cost field (freight/duty/clearing-cost allocation). `agent_core/tally_history/normalize.py::normalize_stock_rows()` (line 45-60) — the richest stock schema in the codebase — carries only `product, quantity, rate, value, as_on_date`; no batch dimension. |
| 3 | **Closing stock quantity and valuation** | **Partially implemented** | Quantity: real and live (`utils/stock_loader.get_stock_summary/get_combined_stock_df`, wrapped by `agent_core/agents/_shared_inventory_data.py:13-25`). Valuation: a real `value` field exists in exactly one source — `data/permaweld.db`'s SQLite `stock` table (`product_name, category, quantity, rate, value, closing_bal, last_updated`), read by `load_stock_value_from_sqlite()` (`_shared_inventory_data.py:37-76`). That value is a **passthrough of whatever Tally itself last computed** — there is no independent FIFO, weighted-average, or any other valuation engine anywhere in this codebase. The function's own docstring flags it "stale (~107 days as of [the prior] audit)" and only refreshed by an **on-demand** sync (`POST /api/live-sync/sync`), never automatic. **Zero test coverage**: `grep -rl "load_stock_value_from_sqlite\|_stock_value\b" tests/*.py` returns no files. |
| 4 | **Product weight and value as a percentage of total sales** | **Not implemented** | No `weight` field exists anywhere in the stock, invoice, or quotation schemas found in this audit (`modules_data.py`, `normalize_stock_rows`, `InvoiceItem`/`InvoiceRecord` in `next-app/types/invoices.ts`). "Value as % of total sales" has the same gap as capability #1 — the underlying revenue-by-product aggregation exists, the %-of-total presentation does not. |
| 5 | **Stock value percentage versus sales percentage** | **Not implemented** | Depends on both #1 (sales %) and #3 (stock valuation), neither of which independently produces a ranked %-of-total figure today. No function anywhere computes or compares "this product is X% of stock value and Y% of sales" — would need to be newly built, combining two currently-separate, partially-weak sources. |
| 6 | **Working-capital allocation and reorder recommendations** | **Partially implemented, with a significant quality caveat** | Reorder candidates are real and derived from actual data: `agent_core/agents/inventory_agent.py::_reorder_recommendations()` (line 314-333) classifies out-of-stock products as STRONG/WEAK based on real dispatch-log activity. **Working capital is heavily heuristic**, not a real calculation: `smart_accounts.py::calculate_working_capital()` (line 394-444) computes `stock_value` as `sum(balance_column) * 5000` — an **arbitrary hard-coded multiplier**, with a fallback of `total_rev * 0.15` (a fabricated 15%-of-revenue guess) if that fails (lines 404-416); `payables_est = total_rev * 0.20` is also a fixed 20% guess (line 418); the USD rate is hard-coded at `96.13` (line 402), not live. Reorder recommendations and working capital are **never connected** — there is no "allocate ₹X of available working capital toward reordering Y" logic anywhere. The only test touching this function, `tests/test_phase56_cache_consistency.py` (line 394-425), checks cache-invalidation idempotency only — it asserts `before == after`, never that the figure is correct. |

**Pattern across all six**: real, tested data pipelines exist for quantities and revenue; **valuation, costing, and %-of-total presentation layers are the consistent gap**. This is a presentation/calculation gap, not a data-access gap — the underlying raw numbers are already being read correctly.

---

## 3. Required Data-Field Checklist

### 3.1 Customer (identity registry — `agent_core/customer_identity/models.py::CanonicalCustomerRecord`, line 41-50)
| Field | Type | Notes |
|---|---|---|
| `canonical_customer_id` | string | System-generated, never supplied by an import |
| `display_name` | string | First raw name seen |
| `normalized_customer_name` | string | `strip().casefold()` of display_name |
| `aliases` | list[string] | Human-verified only — **never auto-populated by any ingestion code**; this is enforced by the identity-safety rule documented at `tools.py:16-23` (no tool/importer may call `resolve_or_create_canonical_customer()`'s merge path without human review) |
| `source_records[]` | list of `{source_system, source_customer_name, first_seen, last_seen}` | One entry per source file a name was seen in |

**Validation rule already enforced**: a new customer name is never silently merged into an existing canonical record — only `EXACT`/`ALIAS`-confidence matches resolve automatically (`match_method` field); anything else returns `MATCH_REVIEW_REQUIRED` or `CONFLICT` and must be reviewed through the existing Customer Identity Review screen.

### 3.2 Invoice (`fastapi_service/routers/invoices.py:91-107`, `next-app/types/invoices.ts`)
| Field | Type/Format | Notes |
|---|---|---|
| `invoice_no` | string | Unique |
| `invoice_date` | string, `YYYY-MM-DD` | |
| `client_name` | string | Matched against customer identity by normalized-name |
| `state` | string | For GST type determination |
| `po_no` | string, optional | |
| `items[]` | `{desc, qty, unit, rate}` | No weight/batch/cost field |
| `subtotal`, `gst_rate`, `gst_type`, `cgst/sgst/igst_amount`, `gst_amount`, `grand_total` | numeric | Computed server-side by `calculate_gst()`, never client-supplied |
| `created_at` | string, `YYYY-MM-DD HH:MM` | Stamped at save time — confirmed this session; used for deterministic "latest document" ordering (Phase 83B) |

### 3.3 Quotation (`fastapi_service/routers/quotation.py::_load_log()`, real record inspected this session)
| Field | Type | Notes |
|---|---|---|
| `quote_no` | string | |
| `date` | string, `YYYY-MM-DD` | |
| `category` | string | e.g. "Product" |
| `client` / `client_name` | string | **Both keys exist in real data** — every reader uses a `client_name` ⟶ fallback ⟶ `client` pattern (`quotation.py::intelligence_summary()`); a new importer must follow the same fallback, never assume one key |
| `items[]` | list | Product/description/qty/rate |
| `created_at` | string, `YYYY-MM-DD HH:MM` | Same ordering role as invoices |
| `saved_by` | string | Role/user that created it |

### 3.4 Stock/product (`agent_core/tally_history/normalize.py::normalize_stock_rows`, line 45-60; `utils/stock_loader.py`)
| Field | Type | Notes |
|---|---|---|
| `product` / `product_name` | string | Inconsistent key name between the live-Excel path (`product_name`) and the Tally-sync path (`product`) — **a real, pre-existing inconsistency**, not something to introduce fresh |
| `category`, `sub_category` | string | Live Excel path only |
| `current_stock` / `quantity` | numeric | |
| `rate` | numeric | Only present in the Tally-sync (SQLite) path |
| `value` | numeric | Only present in the Tally-sync (SQLite) path — **Omega/Magna will need this field from day one if any valuation reporting is expected**, since the live-Excel path has none |
| `as_on_date` | string | Snapshot date, not per-row |

### 3.5 Batch / landed cost — no existing schema
No precedent exists in this codebase (§2, capability 2). A new dataset introducing this concept defines new ground, not an extension of an existing one.

### 3.6 Cross-cutting validation rules already established and worth reusing
- Every numeric field is coerced via `pd.to_numeric(..., errors="coerce").fillna(0)` — never a silent crash on a malformed cell, but also never a loud rejection; a new importer should **validate explicitly** (reject on malformed data) rather than inherit this silent-zero convention for a brand-new dataset, which is a weaker guarantee than it looks.
- Dates are normalized through a tolerant `_iso()` helper (`normalize.py:16-24`) — accepts `pd.Timestamp`, `datetime`, `date`, or falls back to `str()`.
- Customer name matching is **always** case/whitespace-normalized (`normalize_customer_name()`, `agent_core/customer_history/keys.py`) before any comparison — never raw string equality.

---

## 4. Tally Connectivity — Verified From Code

**Live connectivity is real, built, and currently NOT connected.** `utils/tally_connector.py::is_tally_running()` (line 49-60) performs an actual `requests.get(url, timeout=3)` against Tally's local HTTP interface (default `http://localhost:9000`) and returns `True` only on HTTP 200 — any exception (connection refused, timeout) returns `False`. This function is a genuine live probe, not a cached flag. A full live-ingestion pipeline exists behind it (`fastapi_service/routers/tally_connect.py`: `/status`, `/fetch/sales|purchases|stock|outstanding`, `/sync-all`, `/ingest-historical`), and `agent_core/tally_history/{normalize,ingestion}.py` is a mature, already-proven pattern for turning Tally's raw rows into this codebase's own historical store.

**Do not assume this is reachable for Omega/Magna.** Per this session's own standing instruction and a prior direct check, Tally connectivity is currently frozen/unreachable in this environment. Any Omega/Magna integration plan must not depend on live Tally access being available; if Omega/Magna data originates from Tally, the safest assumption is a **file-based export**, ingested through a new module modeled on `agent_core/tally_history/normalize.py`, not a live XML pull.

---

## 5. Missing Capabilities and Blockers

1. **No landed-cost or batch-costing concept anywhere** (§2.2) — a genuine net-new build, not an extension.
2. **No independent stock-valuation engine** — the only value source is a stale, Tally-passthrough SQLite table with zero test coverage.
3. **No %-of-total-sales or %-of-total-stock-value presentation function** for products or customers — only a single-top-entry risk-threshold check exists.
4. **Working-capital calculation uses three hard-coded multipliers** (`* 5000`, `* 0.15`, `* 0.20`) and a hard-coded USD rate — not safe to extend to a second product line without first deciding whether Omega/Magna should share or bypass this formula.
5. **No `product_line`/`business_unit` discriminator field** anywhere in the customer, invoice, quotation, or stock schemas. This is the most important structural blocker: importing Omega/Magna records into the existing Permaweld files with no distinguishing field would silently contaminate every existing Permaweld calculation (sales totals, outstanding, stock value, customer identity) the moment it happened.
6. **Inconsistent product-identifier field name** between the live-Excel stock path (`product_name`) and the Tally-sync path (`product`) — any new tool reading both must handle this explicitly; it is a pre-existing wart, not something to copy forward uncritically.

---

## 6. Proposed Integration Flow (recommendation only — not implemented)

The safest approach reuses the **exact pattern `agent_core/tally_history/` already established** for absorbing an external data source without touching any existing Permaweld file:

```mermaid
flowchart LR
    A[Omega/Magna source file\n(CSV/Excel/Tally export)] --> B[New: agent_core/omega_magna/normalize.py\n(own normalize_* functions, mirrors\ntally_history/normalize.py exactly)]
    B --> C[New: agent_core/omega_magna/store.py\n(own JSON/SQLite store, separate file —\nNEVER written into sales_data.xlsx,\noutstanding_data.xlsx, or quote_log.json)]
    C --> D[New tool executors in\nfastapi_service/routers/ai_chat.py\nor agent_core/llm/tools.py]
    D --> E[TOOL_ROLE_REQUIREMENTS +\nTOOL_SCHEMAS entries\n(agent_core/llm/tools.py)]
    E --> F[Existing run_chat() tool-calling loop\n— zero changes]
    F --> G[Existing Action Registry\n(reuse OPEN_CUSTOMER etc. where the\nsame page genuinely applies)]
    H[Existing customer identity store] -. reused, read-only .-> B
    H -. reused, read-only .-> D
```

Key rules for this flow:
- Every Omega/Magna record carries an explicit `business_unit: "omega_magna"` (or similar) field from the moment it is normalized — never inferred, never defaulted.
- Existing Permaweld calculation functions (`smart_accounts.py`, `_shared_sales_data.py`, `stock_intelligence_service.py`, etc.) are **never modified** to "also handle" Omega/Magna inline; a parallel, business-unit-scoped reader is built instead, following the same "shared accessor module" pattern `_shared_sales_data.py`/`_shared_inventory_data.py` already use.
- Customer identity is reused as-is (it is already business-unit-agnostic by design — §3.1) — an Omega/Magna customer resolves through the same `_resolve_customer_identity()` chokepoint, never a second matcher.
- If any %-of-total, valuation, or working-capital figure is needed for Omega/Magna, it should be built as a **new, explicitly-labeled function** (not a retrofit of `calculate_working_capital()`'s hard-coded multipliers) so Permaweld's existing (already-fragile) figures are never silently changed by a second product line sharing the same formula.

---

## 7. Data Validation and Business-Calculation Test Plan

Mirroring this repo's established test conventions (`tests/test_phase75_action_navigation.py`, `tests/test_phase79_financial_summary_migration.py`, `tests/test_phase83a_jarvis_coverage.py`, `tests/test_phase83b_entity_context.py`: `unittest.TestCase` classes, mocked data-layer boundaries, an explicit RBAC-preservation class, a schema/role-consistency guard test):

**A. Schema/ingestion validation (once a real sample file exists)**
1. Every required field present and correctly typed after normalization (mirrors `normalize_voucher_rows`'s own exactness contract).
2. A malformed/missing required field is rejected explicitly (not silently zeroed) — a new, stricter contract than the existing `fillna(0)` convention, tested directly.
3. `business_unit`/`product_line` tag is present on every normalized record, with no path that produces a record without it.
4. Customer names resolve through the existing `_resolve_customer_identity()` with the same VERIFIED/MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED outcomes — a mocked-store test confirming no new matching logic was introduced.

**B. Calculation correctness (once real totals are known from the source)**
5. Sum of per-product contribution-% figures equals exactly 100% (±rounding) for a known total.
6. Sum of per-customer contribution-% figures equals exactly 100% (±rounding) for a known total, and ties to the same aggregate total `_shared_sales_data.py::load_all_years_combined()`-style summation already produces.
7. Closing stock valuation, once a real valuation method is chosen, reconciles to a known source total provided with the sample data (e.g., "total stock value per the source export is ₹X" — the test asserts the computed total matches X, not an assumed figure).
8. Stock-value-% vs sales-% comparison: for a product with known inputs, the test computes both percentages independently and checks the function returns the same two numbers — never a single hard-coded expectation invented without a real source figure.
9. If any working-capital or landed-cost figure is implemented, no hard-coded multiplier may appear uncommented — a guard test asserting no `* 5000`-style arbitrary literal exists in the new calculation module, mirroring the spirit of `test_tools_module_never_imports_raw_data_access_libraries`.

**C. Architecture-safety guards (no new data needed — these can be written before any import)**
10. **RBAC preservation**: every new tool name appears in both `TOOL_ROLE_REQUIREMENTS` and `TOOL_SCHEMAS`, with a role tuple matching whatever REST endpoint underlies it (same style as `tests/test_phase83a_jarvis_coverage.py::TestRbacUnchanged`).
11. **Isolation guard**: a test proving no Omega/Magna record ever appears in a Permaweld-only aggregate (e.g., `get_sales_intelligence`'s business-wide total) unless explicitly requested — and vice versa.
12. **No duplicate action type**: a new `ui_action` type is only added if no existing `OPEN_*`/`GENERATE_*` type already fits; a guard test cross-checks `ACTION_PARAM_SCHEMA` (backend) against `ACTION_PARAM_KEYS` (frontend) for 1:1 parity, exactly as already done for every prior phase's additions.
13. **Context non-contamination**: an Omega/Magna customer resolution never overwrites a Permaweld `active_customer` context entry incorrectly, or vice versa — test with two sequential resolutions in the same conversation.

---

## 8. Recommended Next Implementation Step

**Do not start with the AI tools.** Start with the narrowest possible, fully-isolated building block:

1. Obtain one small, real Omega/Magna sample export (even 10-20 rows) covering customer + invoice/sale lines.
2. Build `agent_core/omega_magna/normalize.py` alone — pure functions, no store, no tool, following `tally_history/normalize.py`'s exact shape — and write Test Plan item A1-A3 against the real sample.
3. Only after normalization is proven correct against the real sample, add a minimal read-only store and exactly one AI tool (e.g. a customer-scoped summary), registered the standard way (§1.1), with Test Plan items 10-13.
4. Defer valuation/%-of-total/working-capital work until a real source-provided total is available to validate against (Test Plan items 5-9) — building those calculations against assumed numbers risks repeating `calculate_working_capital()`'s own hard-coded-multiplier problem for a second product line.

---

## Executive Summary

Permaweld AI's tool-calling architecture (Tool Registry + RBAC + Action Registry + conversation context) is mature, proven across 25 tools and 11 phases, and **fully reusable for Omega/Magna with zero structural changes** — a new data domain plugs in by adding registry entries and a thin executor, exactly like every prior addition.

The underlying business calculations are a mixed picture. Sales and stock **quantity/movement** data access is real, live, and tested. **Valuation, costing, and percentage-of-total presentation are the consistent, repeated gap**: no landed-cost or batch-costing concept exists anywhere in the codebase; stock valuation is a stale, untested, Tally-passthrough figure with no independent calculation engine; working-capital allocation relies on three hard-coded arbitrary multipliers rather than real costing; and no function anywhere returns a full ranked %-of-total-sales breakdown by product or customer (only a single-top-entry risk alert exists).

The single biggest blocker for Omega/Magna specifically is structural, not computational: **no `product_line`/`business_unit` field exists anywhere in the customer, invoice, quotation, or stock schemas.** Importing a second business's data into the existing files without first adding this discriminator would silently contaminate every existing Permaweld figure. The safe path is a fully parallel ingestion module (modeled on `agent_core/tally_history/`), its own store, its own tools — never a modification to an existing Permaweld calculation file.

Tally live connectivity is real, well-built, and currently unreachable in this environment (verified from `is_tally_running()`'s own code, not assumed) — Omega/Magna's integration plan should not depend on it being available.

**Recommended first step:** normalize one small real sample against a new, isolated module and validate it in isolation before building any tool or calculation on top of it.
