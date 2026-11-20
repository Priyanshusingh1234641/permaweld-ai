# Unify-the-assistant, Step 2 — "ask anything" tool coverage audit

Every data domain/page in the app, the real read-only tool that answers
a chat question about it, and whether that tool already existed or was
added this phase. "Gap fixed" is blank when no gap existed — the
existing tool (or `query_metric`) already covered it.

| Domain | Tool | Gap fixed |
|---|---|---|
| Sales | `get_sales_intelligence` (+ `query_metric` for sales_amount/sales_qty by dimension) | — already covered |
| Purchases | `query_metric` (purchase_amount/purchase_qty by dimension) | — already covered |
| Purchase history (per-party Tally vouchers) | `get_purchase_history` | — already covered |
| Outstanding | `get_outstanding_intelligence` (+ `query_metric` for outstanding_amount) | — already covered |
| Collections | `get_collection_intelligence` | — already covered |
| P&L (provisional) | `get_financial_summary` (`pl` field; health_status/provisional framing already in the dashboard it reads) | — already covered |
| Stock (latest stock-manager-report qty + Tally value) | `get_inventory_intelligence` (+ `query_metric`'s `stock_qty` redirect to the latest stock-manager report, `stock_value` from Tally) | — already covered |
| Dispatch (where / when / LR) | `get_dispatch_info` **(new)** | No tool read `utils.stock_loader.get_dispatch_df()` (delivery_place/dkt_no/dates) at all — only the REST endpoint existed |
| Tenders + GeM leads | `get_tender_status` **(new)** | No tool read tender pipeline status or `agent_core/gem_tender_extension`'s captured leads — `get_quotation_by_reference` only covers quotations, not tenders |
| Quotations / RFQs | `get_quotation_by_reference`, `get_latest_quotation_for_customer`, `generate_quotation_pdf` | — already covered |
| Invoices | `get_invoice_by_reference`, `get_latest_invoice_for_customer` | — already covered |
| Customers | `get_customer_360` | — already covered |
| Visits / follow-ups | `get_visit_schedule` **(new)** | No tool read `visit_tracker.py` (visit history, follow-ups due) at all |
| Approvals pending | `get_pending_approvals` **(new)** | No tool read the unified pending-approvals queue (`services.unified_approvals_service.list_unified_pending`) — `get_automation_status` covers automation health, not the approval backlog |
| Alerts | `get_alerts` **(new)** | No tool read the Alert Center's own role-filtered alert groups (`routers.alerts._compute_alerts` + `legacy_alert_access`) |
| Data accuracy | `get_data_accuracy_report` **(new)** | No tool read `agent_core/data_accuracy/service.py`'s cached report (app-vs-Tally reconciliation findings) |
| Schedules / automation status | `get_automation_status` | — already covered |
| Business intelligence / recommendations / daily briefing | `get_business_intelligence`, `get_recommendations`, `get_daily_briefing` | — already covered |
| Forecasting | `get_forecast` | — already covered |
| Tally (general) | `get_tally_intelligence` | — already covered |
| Business performance | `get_business_performance` | — already covered |
| General cross-domain metrics (sales/purchase/outstanding/stock, by product group/customer/state/month/fiscal year) | `query_metric` | — already covered |

## Layering

- `get_dispatch_info`, `get_tender_status`, `get_visit_schedule`,
  `get_data_accuracy_report` live in `agent_core/llm/tools.py`
  (`AGENT_CORE_TOOL_EXECUTORS`) — same layer as `get_purchase_history`/
  `get_tally_intelligence`, since their data sources
  (`utils.stock_loader`, `utils.tender_loader`,
  `agent_core.gem_tender_extension`, `visit_tracker`,
  `agent_core.data_accuracy.service`) are all reachable from
  `agent_core` directly.
- `get_pending_approvals` and `get_alerts` live in
  `fastapi_service/routers/ai_chat.py` (`extra_tool_executors`), the
  same reason `get_recommendations`/`get_collection_intelligence`/
  `get_financial_summary` already do: their real data sources
  (`services.unified_approvals_service`, `routers.alerts`) are
  `fastapi_service`-layer modules `agent_core/llm/tools.py` is not
  allowed to import (enforced by that file's own
  `test_tools_module_never_imports_raw_data_access_libraries` guard).
- Role gates (`TOOL_ROLE_REQUIREMENTS`) and schemas (`TOOL_SCHEMAS`) for
  all six stay in `agent_core/llm/tools.py`, same convention as every
  other `fastapi_service`-layer tool.

## RBAC (matches the real page/endpoint each tool mirrors)

| Tool | Allowed roles | Matches |
|---|---|---|
| `get_dispatch_info` | md, desk4 | `stock.routes.ts`'s `requireRole("md","desk4")` on `GET /dispatch-log` |
| `get_tender_status` | md, desk2 | `tender.routes.ts`'s `requireRole("md","desk2")` and `gem_extension.py`'s `ALLOWED_LEAD_ROLES` |
| `get_visit_schedule` | md, desk1 | `visitTracker.routes.ts`'s `requireRole("md","desk1")` (SALES_ROLES) |
| `get_data_accuracy_report` | md | `data_accuracy.py`'s `_require_md` |
| `get_pending_approvals` | md | `unified_approvals_service.py`'s `_require_md` |
| `get_alerts` | md, desk1, desk2, desk3, desk4 | `alerts.routes.ts`'s `requireAuth`-only gate (ALL_DESK_ROLES) and `alerts.py`'s `KNOWN_ROLES` |

All six are read-only — none attach a write-capable action, and none
appear in `WRITE_CAPABLE_TOOL_NAMES`, so they are offered on voice turns
exactly like every other read-only tool.
