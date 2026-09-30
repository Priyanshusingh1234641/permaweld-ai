# Event Routing Map — Phase 5

Deterministic `EventType -> agent workflow` routing table. No LLM chooses
which agents run for a given event — this table is the single source of
truth, enforced in code at `agent_core/automation/event_router.py`.

## Domain Event Types (`EventType`, `agent_core/automation/event_types.py`)

| EventType | Backed by (real agent signal) |
|---|---|
| `FINANCIAL_ANOMALY` | FinancialAgent revenue/expense anomaly findings |
| `SALES_DROP` | BusinessMonitoringAgent `monthly_revenue_drop` finding / SalesIntelligenceAgent revenue-drop finding |
| `INVENTORY_RISK` | InventoryAgent excess/risk-count findings |
| `LOW_STOCK` | InventoryAgent out-of-stock / low-stock findings |
| `EXCESS_STOCK` | InventoryAgent excess-stock findings |
| `OUTSTANDING_RISK` | OutstandingAgent aging/critical-risk findings |
| `FORECAST_RISK` | ForecastingAgent `analyze_business_risks()` findings |
| `MANUAL_EVENT` | Generic — no fixed backing signal, payload must supply `agents` |
| `SCHEDULED_EVENT` | Generic — reserved for a future real scheduler wiring (not used in Phase 5) |
| `TEST_EVENT` | Generic — ad hoc manual testing |

## Routing table (`EVENT_WORKFLOWS`)

| EventType | Agent workflow (ordered, sequential) |
|---|---|
| `SALES_DROP` | `sales_intelligence_agent` → `forecasting_agent` → `financial_agent` |
| `LOW_STOCK` | `inventory_agent` → `forecasting_agent` |
| `EXCESS_STOCK` | `inventory_agent` → `forecasting_agent` |
| `INVENTORY_RISK` | `inventory_agent` → `forecasting_agent` |
| `OUTSTANDING_RISK` | `outstanding_agent` → `financial_agent` |
| `FINANCIAL_ANOMALY` | `financial_agent` → `outstanding_agent` |
| `FORECAST_RISK` | `forecasting_agent` → `financial_agent` |

`GENERIC_EVENT_TYPES = {MANUAL_EVENT, SCHEDULED_EVENT, TEST_EVENT}` have **no
default workflow**. A generic event's `payload` must supply an explicit
`"agents": [...]` list, or `resolve_workflow()` raises `UnroutableEventError`
— this is deliberate: a generic event's meaning is defined entirely by its
caller, so there is no safe default to fall back to.

Every agent_id appearing in the table is verified (by
`tests/test_phase5_orchestration.py::TestEventRouter::test_every_routed_agent_id_is_actually_registerable`)
to be one of the 7 agents actually registered by
`agent_core/integrations/registration.py::register_phase2_agents()`
(financial_agent, business_monitoring_agent, inventory_agent,
outstanding_agent, sales_intelligence_agent, forecasting_agent, tally_agent)
— `business_monitoring_agent` and `tally_agent` are not currently targets of
any workflow (BusinessMonitoringAgent is the event *source*, not a
downstream workflow step; Tally has no automation event type in this
phase).

## Finding → Event translation

`agent_core/automation/event_handlers.py::FINDING_TYPE_TO_EVENT` maps the
literal `"type"` strings BusinessMonitoringAgent's real findings use, to an
`EventType`:

| Finding type (from BusinessMonitoringAgent) | EventType |
|---|---|
| `revenue_drop` | `SALES_DROP` |
| `monthly_revenue_drop` | `SALES_DROP` |
| `customer_concentration` | `SALES_DROP` |
| `product_concentration` | `SALES_DROP` |
| `outstanding_aging_critical` | `OUTSTANDING_RISK` |
| `clients_at_critical_risk` | `OUTSTANDING_RISK` |
| `out_of_stock_high` | `LOW_STOCK` |
| `low_stock_elevated` | `LOW_STOCK` |
| `excess_stock_elevated` | `INVENTORY_RISK` |
| `business_risk` | `FORECAST_RISK` |

An unmapped finding `"type"` produces **no event** — silently dropped, not
guessed at (verified by
`TestEventHandlers::test_unmapped_finding_type_produces_no_event`).

## Known limitation: `EXCESS_STOCK` domain correlation

`InventoryAgent.DEFAULT_MODES` (Phase 3) does not include `EXCESS_STOCK` by
default. This means the `possible_excess_inventory_risk` correlation in
`insight_combiner.py` only fires when a workflow's payload explicitly
requests `{"modes": ["EXCESS_STOCK"]}` for `inventory_agent` — which the
`LOW_STOCK` / `INVENTORY_RISK` / `EXCESS_STOCK` routes above do **not** do
automatically. This was a deliberate Phase 5 scoping decision (see
`INSIGHT_ENGINE_RULES.md`): rather than adding an event-type-specific
default-payload-injection layer to the orchestrator (unneeded complexity for
one correlation), the requirement is documented here, and the test suite
(`test_excess_inventory_correlation_fires_with_synthetic_signals`, plus the
live `/workflow/test` smoke test with explicit
`{"agents": [...], "modes": ["EXCESS_STOCK"]}`) demonstrates the correlation
firing correctly when a caller requests the needed capability — matching
realistic manual-orchestration usage where an operator investigating a sales
drop would deliberately ask for excess-stock detail too.
