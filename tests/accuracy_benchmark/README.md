# JARVIS Accuracy-First Upgrade — Phase 6 Benchmark

1,014 synthetic evaluation questions for the Permaweld AI business
assistant ("JARVIS"), organized by category per the governing directive:

| File | Category | Required count |
|---|---|---|
| `questions_inventory.py` | Inventory and stock | 302 |
| `questions_sales_finance_receivables.py` | Sales, finance, margins and receivables | 204 |
| `questions_forecasting_decision_support.py` | Forecasting and decision support | 150 |
| `questions_reconciliation_anomaly.py` | Reconciliation and anomalies | 104 |
| `questions_purchasing_suppliers_operations.py` | Purchasing, suppliers and operations | 102 |
| `questions_multistep_followup_safety.py` | Multi-step reasoning, follow-ups, ambiguity and safety | 152 |

The required counts above went up by 2 per category (except
forecasting/decision support) in the unify-the-assistant Step 5 pass,
which added 2 golden-eval questions for each of 7 previously-uncovered
or newly-tool-backed domains: dispatch, tenders + GeM leads, visits/
follow-ups, pending approvals, alerts, data accuracy, and the latest
stock-manager-report-vs-Tally reconciliation (which reuses the existing
`get_inventory_intelligence` fixture — no new tool fixture needed for
that last one). See `schema.py`'s `REAL_TOOL_NAMES`/`REAL_TOOL_ROLES`
and `fixtures.py`'s own scenario builders for the 6 newly fixtured
tools.

Every record follows the shared schema in `schema.py` — see that file's
module docstring for the authoritative field-by-field definition.
`test_benchmark_structure.py` validates every record in every file
against that schema and against the real, currently-registered tool
list (so no question can reference a tool that doesn't exist).

## This is a synthetic fixture set, not real business data

Every customer name, amount, product, and scenario in this benchmark is
invented for testing purposes and labeled as such. None of it is a real
Permaweld business record. Nothing in this directory reads from or
writes to `data/`, any database, or any Kill Switch state — these are
plain Python data files (lists of dicts), not executable scenarios.

## Phase 7 — the evaluation runner (`runner.py`, `grading.py`, `fixtures.py`)

`runner.py` executes this benchmark. It never calls the Claude/Anthropic
API, never writes to any file under `data/`, never touches Kill Switch
state, and never executes a write-capable tool.

```
./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py                     # synthetic mode (default)
./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --category inventory
./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --show-failures
./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --json-out out.json
./.venv/Scripts/python.exe tests/accuracy_benchmark/runner.py --live-data          # opt-in, see below
```

Deterministic tests for the runner itself live in
`test_evaluator_synthetic.py` and run under normal `pytest` collection
like any other test in this repo.

### What this runner actually tests (and what it honestly can't)

Each question is classified into exactly one of four tiers, using only
its own static fields — classification never executes anything:

- **RBAC_CHECK** — `expected_result_type == "unauthorized"` with a named
  tool. Calls the REAL, live `agent_core.llm.tools.is_tool_allowed()`
  registry. No business data involved at all.
- **TOOL_LAYER_CHECK** — a single real tool this runner has a
  deliberately-modeled synthetic fixture for (`fixtures.py`, 15 tools:
  the original 9 — `get_inventory_intelligence`,
  `get_outstanding_intelligence`, `get_financial_summary`,
  `get_forecast`, `get_sales_intelligence`, `get_customer_360`,
  `get_purchase_history`, `get_automation_status`,
  `get_business_intelligence` — plus the 6 added in the unify-the-
  assistant Step 5 pass for that phase's new tools: `get_dispatch_info`,
  `get_tender_status`, `get_visit_schedule`, `get_data_accuracy_report`,
  `get_pending_approvals`, `get_alerts`). Runs the REAL tool-executor
  function from `agent_core/llm/tools.py` (or, for `get_financial_summary`/
  `get_pending_approvals`/`get_alerts`, `fastapi_service/routers/
  ai_chat.py`) with its one real underlying service call mocked to a
  small, synthetic, deterministic payload — the same patch seam
  `tests/test_phase79_financial_summary_migration.py` and other
  existing dedicated test files already use for their own tools, never
  a new mocking convention. The tool's REAL status/shape is then
  checked against what `expected_result_type` implies. Run
  `runner.py` with no arguments for the current totals (as of the Step
  5 pass: 487 PASS, 0 FAIL, 193 UNSUPPORTED, 334 NOT_EVALUATED, out of
  1,014 questions).
- **CAPABILITY_GAP** — `currently_supported: False` in the benchmark
  itself. Never executed. Reported as `UNSUPPORTED`, always separate
  from PASS/FAIL, so a known gap can never inflate or deflate a pass
  rate (directive requirement #7).
- **NOT_EVALUATED** — everything else: a multi-tool sequence (712/1,000
  questions name exactly one tool, but 109+17+1 name two, three, or
  four — sequencing and cross-call reasoning is Claude's job, not a
  single mocked call's), a tool with no fixture built yet, or — the
  largest group — a question whose correct answer depends on Claude's
  own natural-language reasoning: selecting the right tool from free
  English/Hindi/Hinglish text, resolving an ambiguous follow-up,
  labeling a hypothetical, or planning a multi-step answer. Grading any
  of that honestly requires a real, paid Anthropic API call, which this
  runner deliberately never makes (directive requirement #11: "Do not
  make paid external model calls part of the default test suite"). A
  future, explicitly separate, cost-aware mode could sample a handful
  of questions through the real `ask_business_question()` pipeline —
  it does not exist today, and nothing here should be read as a step
  toward adding it silently.

PASS and FAIL only ever come from code that was **actually executed**
this run. UNSUPPORTED and NOT_EVALUATED never execute anything — the
difference between them is *why*: UNSUPPORTED is the benchmark's own
honest admission of a known gap; NOT_EVALUATED is this runner's own
honest admission that it has no safe, deterministic way to grade that
particular question.

### `--live-data`: opt-in, read-only smoke test (not per-question grading)

The 1,000 questions reference synthetic entities ("Synthetic Fixture
Customer A") that do not exist in real business data, and this runner
will never fabricate or guess a real customer/product name to search
for. So `--live-data` does **not** grade the 1,000 questions against
real data. It performs a narrower, separate, read-only smoke test: it
calls each of the 6 business-wide, no-argument tools
(`get_inventory_intelligence`, `get_outstanding_intelligence`,
`get_financial_summary`, `get_forecast`, `get_automation_status`,
`get_business_intelligence`) exactly once, per currently-permitted
role, with **nothing mocked**, and confirms each one still runs
successfully against today's real data without raising. This is the
full, safe extent of directive requirement #8 ("live, authorized,
read-only evaluation... only if the existing architecture safely
supports it") without guessing at real business content. It must only
ever be run manually, on explicit request — never by pytest, never on
a schedule.

## `currently_supported`

Each question records whether the present implementation can actually
satisfy its `expected_assertion`, based on the Phase 1 architecture audit
already on file (traced data sources, calculation formulas, and known
gaps such as: no reorder-quantity formula, no incoming-purchase-order or
supplier-lead-time data, no cross-source reconciliation beyond the
existing stock check, and `get_financial_summary`'s P&L profit/margin
figures being fixed-percentage models rather than ledger actuals). A
`False` value is an honest capability-gap record, not a failing test —
nothing here is fixed merely to make this flag `True`; see the
directive's own Phase 7 ("fix verified defects only").
