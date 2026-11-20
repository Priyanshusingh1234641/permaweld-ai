"""Phase 7 — deterministic synthetic fixtures for the accuracy-benchmark
evaluation runner.

Each function below patches the REAL service-layer function a real tool
executor in agent_core/llm/tools.py actually imports and calls — the
EXACT same seam tests/test_phase79_financial_summary_migration.py (and
other existing dedicated test files) already patch for their own tools
— then returns a context manager. Inside that context manager, calling
the real tool executor (e.g. `agent_core.llm.tools.tool_get_inventory_intelligence`)
exercises the REAL tool-wrapper code (field selection, bounding,
_data_freshness, ui_action, RBAC try/except) against a small, synthetic,
hand-built data payload — never a real file under data/, never a real
database.

Patch points were found by reading each tool executor's own source in
agent_core/llm/tools.py during this phase (see each function's
docstring below for the exact call site).

Scenarios per tool are named consistently:
  "normal"    — a successful, data-bearing result.
  "empty"     — a genuine not-available / no-data result.
  "ambiguous" — (identity-resolution tools only) a name that matches
                more than one real customer (MATCH_REVIEW_REQUIRED).
  "unmatched" — (identity-resolution tools only) a name that matches no
                real customer at all.
"""
from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import MagicMock, patch


@contextmanager
def _patch_data_freshness_as_never_synced():
    """_data_freshness() (agent_core/llm/tools.py) reads
    agent_core.data_ingestion.freshness.get_source_status_store() — used
    by several tools below alongside their own main patch. Faked to a
    store whose .get() returns None, which the real function already
    turns into an honest NEVER_SYNCED record (tools.py:149-150) — no
    real ingestion-status file is read."""
    fake_store = MagicMock()
    fake_store.get.return_value = None
    with patch("agent_core.data_ingestion.freshness.get_source_status_store", return_value=fake_store):
        yield


# ---------------------------------------------------------------------------
# get_inventory_intelligence
# Patch site: agent_core/llm/tools.py:543, imports
# agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence
# ---------------------------------------------------------------------------
_STOCK_NORMAL = {
    "status": "OBSERVED",
    "products": [
        {"product": "6013 Welding Electrode 3.15mm", "current_stock": 120},
        {"product": "MIG Wire ER70S-6 1.2mm", "current_stock": 0},
    ],
    "health_summary": {"total_products": 2, "out_of_stock_count": 1},
    "alerts": [{"product": "MIG Wire ER70S-6 1.2mm", "severity": "HIGH", "message": "Out of stock"}],
    "reorder_recommendations": {"status": "DATA_NOT_AVAILABLE"},
    "reconciliation": {
        "data_quality": "DISCREPANCY_DETECTED",
        "note": "Synthetic fixture discrepancy for evaluation only.",
        "products_checked": 2,
        "matched_count": 1,
        "discrepancy_count": 1,
        "unavailable_for_check_count": 0,
        "discrepancies": [{"product": "MIG Wire ER70S-6 1.2mm", "balance": 0, "expected": 5}],
    },
}
_STOCK_EMPTY = {
    "status": "NOT_AVAILABLE",
    "products": [],
    "health_summary": None,
    "alerts": [],
    "reorder_recommendations": {"status": "DATA_NOT_AVAILABLE"},
    "reconciliation": None,
}


@contextmanager
def inventory_scenario(name: str):
    payload = {"normal": _STOCK_NORMAL, "empty": _STOCK_EMPTY}[name]
    with _patch_data_freshness_as_never_synced():
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=dict(payload)):
            yield


# ---------------------------------------------------------------------------
# get_outstanding_intelligence
# Patch site: agent_core/llm/tools.py:480, imports
# agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence
# ---------------------------------------------------------------------------
_OUTSTANDING_NORMAL = {
    "status": "OBSERVED",
    "number_of_customers_with_outstanding": 2,
    "daily_status": "NORMAL",
    "customers": [
        {"client": "Synthetic Fixture Customer A", "total_outstanding": 150000},
        {"client": "Synthetic Fixture Customer B", "total_outstanding": 42000},
    ],
    "alerts": [{"client": "Synthetic Fixture Customer A", "severity": "MEDIUM", "message": "Overdue 45 days"}],
}
_OUTSTANDING_EMPTY = {
    "status": "NOT_AVAILABLE",
    "number_of_customers_with_outstanding": 0,
    "daily_status": "NO_DATA",
    "customers": [],
    "alerts": [],
}


@contextmanager
def outstanding_scenario(name: str):
    payload = {"normal": _OUTSTANDING_NORMAL, "empty": _OUTSTANDING_EMPTY}[name]
    with _patch_data_freshness_as_never_synced():
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=dict(payload),
        ):
            yield


# ---------------------------------------------------------------------------
# get_financial_summary (executor lives in fastapi_service/routers/ai_chat.py)
# Patch site: ai_chat.py:745, imports smart_accounts.get_complete_dashboard
# — the EXACT patch tests/test_phase79_financial_summary_migration.py
# already uses for this tool; reused verbatim here, not duplicated.
# ---------------------------------------------------------------------------
_DASHBOARD_NORMAL = {
    "pl": {
        "total_revenue": 1000000.0, "gross_profit": 450000.0, "gp_margin": 45.0,
        "ebitda": 300000.0, "ebitda_margin": 30.0, "net_profit": 225000.0, "np_margin": 22.5,
        "collection_pct": 80.0,
    },
    "wc": {"stock_value": 200000.0, "receivables": 500000.0, "net_working_capital": 500000.0},
    "gst": {"cgst": 9000.0, "sgst": 9000.0, "igst": 18000.0, "total_gst": 36000.0},
    "salary": {"emp_count": 12, "total_annual_ctc": 4140000.0},
    "outstanding": {"total_outstanding": 500000.0, "od_pct": 20.0},
    "od_settings": {"od_limit": 2500000.0, "bank": "Synthetic Bank"},
    "health_score": 85,
    "health_status": "Excellent",
    "generated_at": "01-Jan-2026 00:00",
}
_DASHBOARD_EMPTY = None  # exercises _tool_get_financial_summary's own NOT_AVAILABLE path


@contextmanager
def financial_summary_scenario(name: str):
    payload = {"normal": _DASHBOARD_NORMAL, "empty": _DASHBOARD_EMPTY}[name]
    with patch("smart_accounts.get_complete_dashboard", return_value=payload):
        yield


# ---------------------------------------------------------------------------
# get_forecast / get_sales_intelligence
# Patch site: agent_core/llm/tools.py:298 and :256, both call the
# MODULE-LEVEL `_dispatch_agent` function defined in the SAME file
# (agent_core/llm/tools.py:163) — patched there directly rather than at
# the deeper AgentDispatcher layer, matching how a bare in-module name
# must be patched.
# ---------------------------------------------------------------------------
_FORECAST_NORMAL_DATA = {
    "sales_forecast": {"method": "3-month simple moving average with growth-rate adjustment", "status": "OK", "next_month_estimate": 1100000.0},
    "demand_forecast": {"status": "HEURISTIC_FORECAST", "monthly_demand_est": 15000.0, "limitation": "Fixed 15% assumption, not fitted to real demand history."},
    "inventory_forecast": {"method": "dispatch-velocity ranking, NOT a statistical forecast", "status": "OK"},
    "trend_projection": {"collection_risk": {"source_caveat": "Non-authoritative, unreconciled signal."}},
}
_FORECAST_EMPTY_DATA = {"sales_forecast": None, "demand_forecast": None, "inventory_forecast": None, "trend_projection": None}

_SALES_INTEL_NORMAL_DATA = {
    "sales_summary": {"total_sales": 1000000.0, "period": "synthetic-fixture-month"},
    "growth_analysis": {"growth_pct": 8.0},
}
_SALES_INTEL_EMPTY_DATA = {"sales_summary": None, "growth_analysis": None}


def _dispatch_agent_side_effect(agent_id: str, role: str, input_data: dict, *, scenario: str):
    if agent_id == "forecasting_agent":
        data = _FORECAST_NORMAL_DATA if scenario == "normal" else _FORECAST_EMPTY_DATA
        status = "OBSERVED" if scenario == "normal" else "NOT_AVAILABLE"
        return {"status": status, "summary": "Synthetic fixture forecast.", "findings": [], "recommendations": [], "data": data}
    if agent_id == "sales_intelligence_agent":
        data = _SALES_INTEL_NORMAL_DATA if scenario == "normal" else _SALES_INTEL_EMPTY_DATA
        status = "OBSERVED" if scenario == "normal" else "NOT_AVAILABLE"
        return {"status": status, "summary": "Synthetic fixture sales intelligence.", "findings": [], "recommendations": [], "data": data}
    raise AssertionError(f"fixtures.py has no synthetic scenario for agent_id={agent_id!r}")


@contextmanager
def forecast_scenario(name: str):
    with _patch_data_freshness_as_never_synced():
        with patch("agent_core.llm.tools._dispatch_agent", side_effect=lambda aid, role, data: _dispatch_agent_side_effect(aid, role, data, scenario=name)):
            yield


@contextmanager
def sales_intelligence_scenario(name: str):
    with _patch_data_freshness_as_never_synced():
        with patch("agent_core.llm.tools._dispatch_agent", side_effect=lambda aid, role, data: _dispatch_agent_side_effect(aid, role, data, scenario=name)):
            yield


# ---------------------------------------------------------------------------
# get_customer_360 / get_purchase_history (identity resolution)
# Patch sites: agent_core/llm/tools.py:184/731, both call
# _resolve_customer_identity() (tools.py:82), which itself imports
# agent_core.customer_identity.matcher.match_customer and
# agent_core.customer_identity.store.get_customer_identity_store.
# get_customer_360 additionally imports
# agent_core.customer_identity.customer_360.build_customer_360;
# get_purchase_history additionally imports
# agent_core.tally_history.purchase_history.get_purchase_history_for_party.
# ---------------------------------------------------------------------------
class _FakeMatchResult:
    def __init__(self, status, canonical_customer_id=None):
        self.status = status
        self.canonical_customer_id = canonical_customer_id
        self.tier = 1 if status == "VERIFIED" else None
        self.confidence = 0.99 if status == "VERIFIED" else 0.5
        self.reason = f"synthetic fixture: {status}"
        self.candidate_canonical_id = None
        self.conflicting_candidate_id = None


class _FakeCanonicalRecord:
    def __init__(self, canonical_customer_id, display_name):
        self.canonical_customer_id = canonical_customer_id
        self.display_name = display_name
        self.normalized_customer_name = display_name.casefold()
        self.aliases: list[str] = []


_FIXTURE_CUSTOMER_ID = "FIXTURE-CUST-001"
_FIXTURE_CUSTOMER_NAME = "Synthetic Fixture Customer A"


@contextmanager
def _patch_identity_resolution(name: str):
    """name: 'verified' | 'ambiguous' | 'unmatched'."""
    fake_store = MagicMock()
    if name == "verified":
        fake_store.get_canonical.return_value = _FakeCanonicalRecord(_FIXTURE_CUSTOMER_ID, _FIXTURE_CUSTOMER_NAME)
        match_result = _FakeMatchResult("VERIFIED", _FIXTURE_CUSTOMER_ID)
    elif name == "ambiguous":
        match_result = _FakeMatchResult("MATCH_REVIEW_REQUIRED")
    elif name == "unmatched":
        match_result = _FakeMatchResult("UNMATCHED")
    else:
        raise AssertionError(f"unknown identity scenario {name!r}")

    with patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=fake_store):
        with patch("agent_core.customer_identity.matcher.match_customer", return_value=match_result):
            yield


_CUSTOMER_360_NORMAL_RESULT = {
    "status": "OBSERVED",
    "canonical_customer_id": _FIXTURE_CUSTOMER_ID,
    "identity": {"display_name": _FIXTURE_CUSTOMER_NAME},
    "first_seen": "2025-01-01",
    "last_seen": "2026-01-01",
    "sales_history": {"total_sales": 500000.0},
    "activity_classification": "ACTIVE",
    "outstanding_history": {"outstanding_amount": 50000.0, "outstanding_observation_count": 1},
    "quotation_history": None,
    "products_purchased": [],
    "recent_activity": [],
    "data_completeness_note": None,
    "unresolved_reviews": None,
}


@contextmanager
def customer_360_scenario(name: str):
    """name: 'normal' (VERIFIED + real 360 profile), 'ambiguous', 'unmatched'."""
    if name == "normal":
        with _patch_identity_resolution("verified"):
            with patch("agent_core.customer_identity.customer_360.build_customer_360", return_value=dict(_CUSTOMER_360_NORMAL_RESULT)):
                yield
    elif name in ("ambiguous", "unmatched"):
        with _patch_identity_resolution(name):
            yield
    else:
        raise AssertionError(f"unknown customer_360 scenario {name!r}")


_PURCHASE_HISTORY_NORMAL_RESULT = {
    "status": "OBSERVED",
    "vouchers": [{"voucher_no": "PV-SYNTH-001", "date": "2026-01-05", "amount": 25000.0}],
}
_PURCHASE_HISTORY_EMPTY_RESULT = {"status": "NOT_AVAILABLE", "reason": "No Purchase vouchers ingested for this party (synthetic fixture)."}


@contextmanager
def purchase_history_scenario(name: str):
    """name: 'normal' (VERIFIED + vouchers), 'empty' (VERIFIED + no vouchers), 'ambiguous', 'unmatched'."""
    if name == "normal":
        with _patch_identity_resolution("verified"):
            with patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(_PURCHASE_HISTORY_NORMAL_RESULT)):
                yield
    elif name == "empty":
        with _patch_identity_resolution("verified"):
            with patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(_PURCHASE_HISTORY_EMPTY_RESULT)):
                yield
    elif name in ("ambiguous", "unmatched"):
        with _patch_identity_resolution(name):
            yield
    else:
        raise AssertionError(f"unknown purchase_history scenario {name!r}")


# ---------------------------------------------------------------------------
# get_automation_status
# Patch sites: agent_core/llm/tools.py:834-837, imports
# agent_core.operations.automation_status.get_automation_status,
# agent_core.approval.approval_engine.get_approval_engine,
# agent_core.operations.automation_config.get_automation_config_store.
# ---------------------------------------------------------------------------
_AUTOMATION_STATUS_NORMAL = {
    "system_status": "HEALTHY",
    "checked_at": "2026-01-01T00:00:00",
    "kill_switch": {"is_active": False},
    "active_workflows": 2,
    "failed_workflows": 0,
    "recent_failures": [],
    "circuit_breakers": {},
    "component_health": {"scheduler": "OK"},
}


@contextmanager
def automation_status_scenario(name: str):
    fake_engine = MagicMock()
    fake_engine.list.return_value = []
    fake_config_store = MagicMock()
    fake_config_store.list_all.return_value = []
    with patch("agent_core.operations.automation_status.get_automation_status", return_value=dict(_AUTOMATION_STATUS_NORMAL)):
        with patch("agent_core.approval.approval_engine.get_approval_engine", return_value=fake_engine):
            with patch("agent_core.operations.automation_config.get_automation_config_store", return_value=fake_config_store):
                yield


# ---------------------------------------------------------------------------
# get_business_intelligence
# Patch site: agent_core/llm/tools.py:603, imports
# agent_core.business_intelligence.service.management_business_intelligence
# ---------------------------------------------------------------------------
_BUSINESS_INTEL_NORMAL = {
    "status": "OBSERVED",
    "total_insights": 2,
    "counts_by_category": {"OUTSTANDING_CASH": 1, "STOCK": 1},
    "counts_by_severity": {"HIGH": 1, "MEDIUM": 1},
    "tally_status": "CONNECTED",
    "identity_summary": {"pending_review_count": 0},
    "what_needs_attention": [
        {"insight_id": "fx-1", "category": "OUTSTANDING_CASH", "title": "Synthetic high outstanding", "summary": "Fixture summary.", "severity": "HIGH", "data_quality": "REAL"},
    ],
}
_BUSINESS_INTEL_EMPTY = {
    "status": "OBSERVED",
    "total_insights": 0,
    "counts_by_category": {},
    "counts_by_severity": {},
    "tally_status": "NOT_CONNECTED",
    "identity_summary": {"pending_review_count": 0},
    "what_needs_attention": [],
}


@contextmanager
def business_intelligence_scenario(name: str):
    payload = {"normal": _BUSINESS_INTEL_NORMAL, "empty": _BUSINESS_INTEL_EMPTY}[name]
    with patch("agent_core.business_intelligence.service.management_business_intelligence", return_value=dict(payload)):
        yield


# ---------------------------------------------------------------------------
# Unify-the-assistant, Step 5 — fixtures for the 6 new Step 2 tools.
# Same convention as every fixture above: patch the real data source the
# real tool executor (agent_core/llm/tools.py or
# fastapi_service/routers/ai_chat.py, per that file's own layering
# comment) actually imports and calls.
# ---------------------------------------------------------------------------
import pandas as pd

_DISPATCH_NORMAL_DF = pd.DataFrame(
    [
        {
            "customer": "Synthetic Fixture Customer A", "product": "6013 Welding Electrode 3.15mm", "qty": 500,
            "delivery_place": "Pune", "inv_date": "2026-01-02", "inv_no": "INV-SYNTH-001", "courier": "Synthetic Transport Co.",
            "dkt_no": "LR-SYNTH-001", "dkt_date": "2026-01-02", "delivery_date": "2026-01-05", "remarks": "",
        },
    ]
)
_DISPATCH_EMPTY_DF = pd.DataFrame(columns=["customer", "product", "qty", "delivery_place", "inv_date", "inv_no", "courier", "dkt_no", "dkt_date", "delivery_date", "remarks"])


@contextmanager
def dispatch_info_scenario(name: str):
    payload = {"normal": _DISPATCH_NORMAL_DF, "empty": _DISPATCH_EMPTY_DF}[name]
    with patch("utils.stock_loader.get_dispatch_df", return_value=payload.copy()):
        yield


_TENDER_SUMMARY_NORMAL = {"total_tenders": 5, "won": 2, "lost": 1, "pending": 2, "total_value": 2500000.0}
_GEM_LEADS_NORMAL = [
    {"client_name": "Synthetic Fixture Client A", "offer_no": "GEM-SYNTH-001", "items_summary": "Welding electrodes", "captured_at": "2026-01-01T00:00:00", "status": "new"},
]


@contextmanager
def tender_status_scenario(name: str):
    fake_lead_store = MagicMock()
    fake_lead_store.list_all.return_value = list(_GEM_LEADS_NORMAL) if name == "normal" else []
    with patch("utils.tender_loader.get_tender_summary", return_value=dict(_TENDER_SUMMARY_NORMAL)):
        with patch("agent_core.gem_tender_extension.tender_lead_store.get_gem_tender_lead_store", return_value=fake_lead_store):
            yield


_FOLLOWUPS_DUE_NORMAL_DF = pd.DataFrame(
    [{"Client Name": "Synthetic Fixture Customer A", "Next Follow Up": "2026-01-10", "Purpose": "Quotation follow-up"}]
)


@contextmanager
def visit_schedule_scenario(name: str):
    """name: 'normal' only — followups-due mode always returns status
    OBSERVED even with zero due (tools.py's own branch), so there is no
    genuine not_available scenario to model for the no-customer-name
    path this benchmark exercises."""
    with patch("visit_tracker.get_followups_due", return_value=_FOLLOWUPS_DUE_NORMAL_DF.copy()):
        yield


_DATA_ACCURACY_REPORT_NORMAL = {
    "generated_at": "2026-01-01T00:00:00",
    "tally_connectivity": "CONNECTED",
    "checks": [
        {"name": "sales_vs_tally", "status": "MATCH"},
        {"name": "stock_manager_report_vs_tally", "status": "DISCREPANCY", "detail": "Synthetic fixture discrepancy for evaluation only."},
    ],
    "discrepancy_count": 1,
}


@contextmanager
def data_accuracy_report_scenario(name: str):
    """name: 'normal' only — this tool always returns status OBSERVED on
    success; a discrepancy is reported INSIDE the report's own fields,
    never as a top-level not_available status."""
    with patch("agent_core.data_accuracy.service.get_report", return_value=dict(_DATA_ACCURACY_REPORT_NORMAL)):
        yield


_PENDING_APPROVALS_NORMAL = {
    "count": 2,
    "pending": [
        {"id": "appr-synth-1", "type": "quotation_discount", "requested_by": "desk2", "summary": "Synthetic fixture pending approval."},
        {"id": "appr-synth-2", "type": "credit_note", "requested_by": "desk3", "summary": "Synthetic fixture pending approval."},
    ],
}


@contextmanager
def pending_approvals_scenario(name: str):
    """name: 'normal' only — a PermissionError short-circuits to
    UNAUTHORIZED before this tool's own data call, which is already the
    RBAC_CHECK tier's job (classify_question), not this tier's."""
    with patch("services.unified_approvals_service.list_unified_pending", return_value=dict(_PENDING_APPROVALS_NORMAL)):
        yield


_ALERTS_NORMAL = {
    "total_alerts": 2,
    "alerts": [
        {"id": "alert-synth-1", "category": "STOCK", "severity": "HIGH", "message": "Synthetic fixture: out-of-stock alert."},
        {"id": "alert-synth-2", "category": "OUTSTANDING_CASH", "severity": "MEDIUM", "message": "Synthetic fixture: overdue-payment alert."},
    ],
}


@contextmanager
def alerts_scenario(name: str):
    """name: 'normal' only — this tool always returns status OBSERVED on
    success (zero alerts is still an OBSERVED/empty-list result, not a
    not_available status)."""
    with patch("services.cache.get_or_set", return_value=(dict(_ALERTS_NORMAL), True)):
        with patch("agent_core.alerts.legacy_alert_access.filter_legacy_alerts_for_role", side_effect=lambda data, role: data):
            yield


# ---------------------------------------------------------------------------
# Registry the runner uses to dispatch to the right scenario builder.
# ---------------------------------------------------------------------------
SCENARIO_BUILDERS = {
    "get_inventory_intelligence": inventory_scenario,
    "get_outstanding_intelligence": outstanding_scenario,
    "get_financial_summary": financial_summary_scenario,
    "get_forecast": forecast_scenario,
    "get_sales_intelligence": sales_intelligence_scenario,
    "get_customer_360": customer_360_scenario,
    "get_purchase_history": purchase_history_scenario,
    "get_automation_status": automation_status_scenario,
    "get_business_intelligence": business_intelligence_scenario,
    "get_dispatch_info": dispatch_info_scenario,
    "get_tender_status": tender_status_scenario,
    "get_visit_schedule": visit_schedule_scenario,
    "get_data_accuracy_report": data_accuracy_report_scenario,
    "get_pending_approvals": pending_approvals_scenario,
    "get_alerts": alerts_scenario,
}


_FASTAPI_LAYER_TOOL_NAMES = ("get_financial_summary", "get_pending_approvals", "get_alerts")


def get_tool_executor(tool_name: str):
    """Return the real tool-executor callable for `tool_name`. Most live
    in agent_core.llm.tools; get_financial_summary/get_pending_approvals/
    get_alerts live in fastapi_service/routers/ai_chat.py (layering —
    see that module's own comment, reused here rather than
    re-explained)."""
    if tool_name in _FASTAPI_LAYER_TOOL_NAMES:
        import sys
        from pathlib import Path

        fastapi_dir = Path(__file__).resolve().parents[2] / "fastapi_service"
        if str(fastapi_dir) not in sys.path:
            sys.path.insert(0, str(fastapi_dir))
        import routers.ai_chat as ai_chat

        return getattr(ai_chat, f"_tool_{tool_name}")

    import agent_core.llm.tools as llm_tools

    return getattr(llm_tools, f"tool_{tool_name}")


def run_tool_with_scenario(tool_name: str, scenario: str, role: str, args: dict | None = None) -> dict:
    """Run the REAL tool executor for `tool_name` under the named
    synthetic scenario, with the real underlying service call mocked.
    Returns the tool's real return dict — no simulation of the tool's
    own logic, only of the data beneath it."""
    args = dict(args or {})
    builder = SCENARIO_BUILDERS[tool_name]
    executor = get_tool_executor(tool_name)
    with builder(scenario):
        return executor(args, role)
