"""Phase 60 — Business Performance Intelligence & Executive Decision Support.

All tests use isolated tmp directories/fixtures and monkeypatched data
sources — never the real production sales register, quotation store,
task store, or data/cross_desk_notifications.json. No real customer
message (email/WhatsApp) is ever sent — this phase adds no automated
sweep and no external-messaging code path at all.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.business_performance import driver_analysis, period_comparison  # noqa: E402
from agent_core.quotation_followup.followup_task_store import (  # noqa: E402
    PERFORMANCE_TASK,
    FollowUpTaskStore,
    UnauthorizedTaskChangeError,
)


# ---------------------------------------------------------------------------
# period_comparison.py
# ---------------------------------------------------------------------------


def _fake_agent_result(status="success", data=None, errors=None):
    return {"status": status, "data": data or {}, "errors": errors or []}


class TestPeriodComparison:
    def test_rejects_a_role_outside_md_desk1(self):
        with pytest.raises(period_comparison.UnauthorizedPeriodComparisonError):
            period_comparison.compute_sales_period_comparison("desk3")

    def test_available_when_dispatch_succeeds(self, monkeypatch):
        monkeypatch.setattr(
            period_comparison, "_dispatch_sales",
            lambda role, caps: _fake_agent_result(data={
                "sales_summary": {"freshness_warning": None, "date_range": {"from": "2024-01-01", "to": "2025-01-01"}},
                "period_comparison": {"status": "real", "latest_period": "2025-26", "latest_revenue": 100.0, "previous_period": "2024-25", "previous_revenue": 80.0, "change_pct": 25.0},
                "product_trends": {"compared_years": {"from": "2024-25", "to": "2025-26"}, "products": []},
            }),
        )
        result = period_comparison.compute_sales_period_comparison("md")
        assert result["status"] == "AVAILABLE"
        assert result["revenue_comparison"]["latest_revenue"] == 100.0
        assert result["compared_years"] == {"from": "2024-25", "to": "2025-26"}

    def test_data_not_available_when_dispatch_fails(self, monkeypatch):
        monkeypatch.setattr(period_comparison, "_dispatch_sales", lambda role, caps: _fake_agent_result(status="failed", errors=["no data"]))
        result = period_comparison.compute_sales_period_comparison("md")
        assert result["status"] == "DATA_NOT_AVAILABLE"
        assert "no data" in result["reason"]

    def test_data_not_available_when_fewer_than_2_years(self, monkeypatch):
        monkeypatch.setattr(
            period_comparison, "_dispatch_sales",
            lambda role, caps: _fake_agent_result(data={
                "sales_summary": {}, "period_comparison": {"status": "DATA_NOT_AVAILABLE", "reason": "fewer than 2 fiscal years present"},
                "product_trends": {"status": "DATA_NOT_AVAILABLE"},
            }),
        )
        result = period_comparison.compute_sales_period_comparison("md")
        assert result["status"] == "DATA_NOT_AVAILABLE"


# ---------------------------------------------------------------------------
# driver_analysis.py
# ---------------------------------------------------------------------------


def _sales_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


class TestDriverAnalysis:
    def test_decomposes_real_per_customer_revenue_between_two_years(self, monkeypatch):
        monkeypatch.setattr(
            "agent_core.agents._shared_sales_data.load_all_years_combined",
            lambda: _sales_df([
                {"client_name": "Acme", "year": "2024-25", "gross_total": 1000},
                {"client_name": "Acme", "year": "2025-26", "gross_total": 1500},
                {"client_name": "Beta", "year": "2024-25", "gross_total": 2000},
                {"client_name": "Beta", "year": "2025-26", "gross_total": 1000},
            ]),
        )
        rows = driver_analysis._customer_year_breakdown("2024-25", "2025-26")
        by_client = {r["client"]: r for r in rows}
        assert by_client["Acme"]["change_amount"] == 500
        assert by_client["Acme"]["change_pct"] == 50.0
        assert by_client["Beta"]["change_amount"] == -1000
        assert by_client["Beta"]["change_pct"] == -50.0

    def test_zero_previous_baseline_never_fabricates_a_percentage(self, monkeypatch):
        monkeypatch.setattr(
            "agent_core.agents._shared_sales_data.load_all_years_combined",
            lambda: _sales_df([{"client_name": "NewCo", "year": "2025-26", "gross_total": 5000}]),
        )
        rows = driver_analysis._customer_year_breakdown("2024-25", "2025-26")
        assert len(rows) == 1
        assert rows[0]["change_pct"] is None  # undefined, not 100% or infinite
        assert rows[0]["revenue_previous_period"] == 0.0

    def test_rows_with_zero_revenue_both_years_are_omitted(self, monkeypatch):
        monkeypatch.setattr(
            "agent_core.agents._shared_sales_data.load_all_years_combined",
            lambda: _sales_df([
                {"client_name": "Ghost", "year": "2023-24", "gross_total": 100},  # neither compared year
            ]),
        )
        rows = driver_analysis._customer_year_breakdown("2024-25", "2025-26")
        assert rows == []

    def test_compute_sales_drivers_reuses_a_precomputed_comparison_no_second_dispatch(self, monkeypatch):
        calls = {"n": 0}

        def fake_dispatch(role, caps):
            calls["n"] += 1
            return _fake_agent_result(data={
                "sales_summary": {}, "period_comparison": {"status": "real", "latest_period": "2025-26", "latest_revenue": 100, "previous_period": "2024-25", "previous_revenue": 80, "change_pct": 25.0},
                "product_trends": {"compared_years": {"from": "2024-25", "to": "2025-26"}, "products": []},
            })

        monkeypatch.setattr(period_comparison, "_dispatch_sales", fake_dispatch)
        monkeypatch.setattr("agent_core.agents._shared_sales_data.load_all_years_combined", lambda: pd.DataFrame())

        comparison = period_comparison.compute_sales_period_comparison("md")
        assert calls["n"] == 1
        driver_analysis.compute_sales_drivers("md", comparison=comparison)
        assert calls["n"] == 1  # no second sales_intelligence_agent dispatch

    def test_data_not_available_when_comparison_unavailable(self, monkeypatch):
        monkeypatch.setattr(period_comparison, "_dispatch_sales", lambda role, caps: _fake_agent_result(status="failed", errors=["x"]))
        result = driver_analysis.compute_sales_drivers("md")
        assert result["status"] == "DATA_NOT_AVAILABLE"

    def test_unauthorized_role_is_reported_not_raised(self):
        result = driver_analysis.compute_sales_drivers("desk4")
        assert result["status"] == "UNAUTHORIZED"

    def test_product_drivers_are_read_from_product_trends_unchanged(self, monkeypatch):
        monkeypatch.setattr(
            period_comparison, "_dispatch_sales",
            lambda role, caps: _fake_agent_result(data={
                "sales_summary": {}, "period_comparison": {"status": "real", "latest_period": "2025-26", "latest_revenue": 100, "previous_period": "2024-25", "previous_revenue": 80, "change_pct": 25.0},
                "product_trends": {
                    "compared_years": {"from": "2024-25", "to": "2025-26"},
                    "products": [{"product": "Widget", "trend": "DECREASING", "revenue_2024-25": 500, "revenue_2025-26": 200}],
                },
            }),
        )
        monkeypatch.setattr("agent_core.agents._shared_sales_data.load_all_years_combined", lambda: pd.DataFrame())
        result = driver_analysis.compute_sales_drivers("md")
        assert result["top_product_drivers"][0]["product"] == "Widget"
        assert result["top_product_drivers"][0]["trend"] == "DECREASING"
        assert result["top_product_drivers"][0]["change_amount"] == -300


# ---------------------------------------------------------------------------
# business_intelligence/service.py — Phase 60 insight generation
# ---------------------------------------------------------------------------


class TestPerformanceInsights:
    def test_only_material_changes_become_insights(self, monkeypatch):
        from agent_core.business_intelligence import service as bi_service

        monkeypatch.setattr(
            "agent_core.business_performance.driver_analysis.compute_sales_drivers",
            lambda role: {
                "status": "AVAILABLE",
                "compared_years": {"from": "2024-25", "to": "2025-26"},
                "top_customer_drivers": [
                    {"client": "BigDrop", "revenue_previous_period": 1000, "revenue_latest_period": 500, "change_amount": -500, "change_pct": -50.0},
                    {"client": "TinyChange", "revenue_previous_period": 1000, "revenue_latest_period": 950, "change_amount": -50, "change_pct": -5.0},
                ],
                "top_product_drivers": [],
            },
        )
        insights, dq = bi_service._performance_insights("md")
        titles = [i["title"] for i in insights]
        assert any("BigDrop" in t for t in titles)
        assert not any("TinyChange" in t for t in titles)  # below REVENUE_DROP_PERCENT threshold
        assert dq == bi_service.DQ_SUFFICIENT

    def test_large_decrease_is_high_severity_increase_is_low(self, monkeypatch):
        from agent_core.business_intelligence import service as bi_service

        monkeypatch.setattr(
            "agent_core.business_performance.driver_analysis.compute_sales_drivers",
            lambda role: {
                "status": "AVAILABLE",
                "compared_years": {"from": "2024-25", "to": "2025-26"},
                "top_customer_drivers": [
                    {"client": "BigDrop", "revenue_previous_period": 1000, "revenue_latest_period": 500, "change_amount": -500, "change_pct": -50.0},
                    {"client": "BigRise", "revenue_previous_period": 1000, "revenue_latest_period": 2000, "change_amount": 1000, "change_pct": 100.0},
                ],
                "top_product_drivers": [],
            },
        )
        insights, _ = bi_service._performance_insights("md")
        by_title = {i["title"]: i for i in insights}
        drop = next(i for t, i in by_title.items() if "BigDrop" in t)
        rise = next(i for t, i in by_title.items() if "BigRise" in t)
        assert drop["severity"] == "HIGH"
        assert rise["severity"] == "LOW"

    def test_insufficient_data_when_drivers_unavailable(self, monkeypatch):
        from agent_core.business_intelligence import service as bi_service

        monkeypatch.setattr("agent_core.business_performance.driver_analysis.compute_sales_drivers", lambda role: {"status": "DATA_NOT_AVAILABLE"})
        insights, dq = bi_service._performance_insights("md")
        assert insights == []
        assert dq == bi_service.DQ_INSUFFICIENT

    def test_management_business_intelligence_includes_the_new_category(self, monkeypatch):
        from agent_core.business_intelligence import service as bi_service

        monkeypatch.setattr(bi_service, "_outstanding_insights", lambda role, feed: ([], bi_service.DQ_SUFFICIENT))
        monkeypatch.setattr(bi_service, "_stock_insights", lambda role: ([], bi_service.DQ_SUFFICIENT))
        monkeypatch.setattr(bi_service, "_sales_insights", lambda role: ([], [], bi_service.DQ_SUFFICIENT))
        monkeypatch.setattr(bi_service, "_quotation_insights", lambda qs: ([], bi_service.DQ_INSUFFICIENT))
        monkeypatch.setattr(bi_service, "_tally_insights", lambda: ([], bi_service.DQ_INSUFFICIENT, "TALLY_NOT_CONNECTED"))
        monkeypatch.setattr(bi_service, "_identity_data_quality_insights", lambda: ([], bi_service.DQ_SUFFICIENT, {"verified_customers": 1, "pending_identity_reviews": 0, "total_customer_identities": 1}))
        monkeypatch.setattr(
            bi_service, "_performance_insights",
            lambda role: ([bi_service._make_insight(
                bi_service.CATEGORY_PERFORMANCE, "X — revenue decreased 50.0%", "test", severity="HIGH",
                source_modules=["test"], evidence={"client": "X"}, reason="test", data_quality=bi_service.DQ_SUFFICIENT,
                issue_type="CUSTOMER_REVENUE_SHIFT", discriminator="X",
            )], bi_service.DQ_SUFFICIENT),
        )
        result = bi_service.management_business_intelligence("md")
        assert result["counts_by_category"].get(bi_service.CATEGORY_PERFORMANCE) == 1
        assert result["data_quality_by_category"][bi_service.CATEGORY_PERFORMANCE] == bi_service.DQ_SUFFICIENT


# ---------------------------------------------------------------------------
# action_center/service.py — Phase 60 category reuse
# ---------------------------------------------------------------------------


class TestActionCenterReuse:
    def test_performance_category_maps_to_review_sales(self):
        from agent_core.action_center.service import _CATEGORY_TO_REVIEW_ACTION

        assert _CATEGORY_TO_REVIEW_ACTION["BUSINESS_PERFORMANCE_ATTENTION"] == ("REVIEW_SALES", "/sales-intelligence")

    def test_critical_performance_insight_proposes_a_follow_up_intent_through_the_real_approval_flow(self):
        from agent_core.action_center.service import generate_action_intents
        from agent_core.business_intelligence.service import CATEGORY_PERFORMANCE, DQ_SUFFICIENT, _make_insight

        insight = _make_insight(
            CATEGORY_PERFORMANCE, "Acme — revenue decreased 50.0%", "test", severity="HIGH",
            source_modules=["test"], evidence={"client": "Acme"}, reason="test", data_quality=DQ_SUFFICIENT,
            issue_type="CUSTOMER_REVENUE_SHIFT", discriminator="Acme",
        )
        bi_result = {"what_needs_attention": [insight]}
        intents = generate_action_intents(bi_result, store=_FakeIdentityStore())
        types = {i["action_type"] for i in intents}
        assert "REVIEW_SALES" in types
        assert "CREATE_FOLLOW_UP" in types  # HIGH severity -> side-effect proposal, same as every other category
        follow_up = next(i for i in intents if i["action_type"] == "CREATE_FOLLOW_UP")
        assert follow_up["approval_required"] is True
        assert follow_up["safe_action_type"] == "create_internal_task"

    def test_low_severity_performance_insight_is_review_only_no_side_effect(self):
        from agent_core.action_center.service import generate_action_intents
        from agent_core.business_intelligence.service import CATEGORY_PERFORMANCE, DQ_SUFFICIENT, _make_insight

        insight = _make_insight(
            CATEGORY_PERFORMANCE, "Widget — recorded sales increased 20.0%", "test", severity="LOW",
            source_modules=["test"], evidence={}, reason="test", data_quality=DQ_SUFFICIENT,
            issue_type="PRODUCT_REVENUE_SHIFT", product_ref="Widget",
        )
        intents = generate_action_intents({"what_needs_attention": [insight]}, store=_FakeIdentityStore())
        assert len(intents) == 1
        assert intents[0]["action_type"] == "REVIEW_SALES"
        assert intents[0]["approval_required"] is False


class _FakeIdentityStore:
    def find_by_normalized_name_or_alias(self, name):
        return None


# ---------------------------------------------------------------------------
# followup_task_store.py — Phase 60's third task_type
# ---------------------------------------------------------------------------


class TestPerformanceTaskDomain:
    def test_only_md_can_create_a_performance_task(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        with pytest.raises(UnauthorizedTaskChangeError):
            store.create_task(
                quote_no=None, customer_name="Acme", customer_key=None, assigned_to="desk1",
                due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
                username="d1", role="desk1", task_type=PERFORMANCE_TASK,
            )
        with pytest.raises(UnauthorizedTaskChangeError):
            store.create_task(
                quote_no=None, customer_name="Acme", customer_key=None, assigned_to="desk3",
                due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
                username="d3", role="desk3", task_type=PERFORMANCE_TASK,
            )
        task = store.create_task(
            quote_no=None, customer_name="Acme", customer_key=None, assigned_to="md",
            due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
            username="boss", role="md", task_type=PERFORMANCE_TASK, related_reference="customer:Acme", related_amount=50000.0,
        )
        assert task.task_type == PERFORMANCE_TASK
        assert task.related_reference == "customer:Acme"

    def test_only_md_can_update_a_performance_task(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        task = store.create_task(
            quote_no=None, customer_name="Acme", customer_key=None, assigned_to="md",
            due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
            username="boss", role="md", task_type=PERFORMANCE_TASK,
        )
        with pytest.raises(UnauthorizedTaskChangeError):
            store.update_task(task.task_id, "d1", "desk1", status="COMPLETED")
        updated = store.update_task(task.task_id, "boss", "md", status="COMPLETED")
        assert updated.status == "COMPLETED"


# ---------------------------------------------------------------------------
# business_performance_service.py — orchestration, RBAC, cross-domain safety
# ---------------------------------------------------------------------------


class TestBusinessPerformanceService:
    def test_get_overview_rejects_non_md(self):
        from services.business_performance_service import get_overview

        with pytest.raises(PermissionError):
            get_overview("desk1")

    def test_create_performance_task_rejects_non_md(self, monkeypatch, tmp_path):
        monkeypatch.setattr(
            "agent_core.quotation_followup.followup_task_store.get_followup_task_store",
            lambda: FollowUpTaskStore(store_dir=tmp_path / "tasks"),
        )
        from agent_core.quotation_followup.followup_task_store import UnauthorizedTaskChangeError as StoreAuthErr
        from services.business_performance_service import create_performance_task

        with pytest.raises(StoreAuthErr):
            create_performance_task(
                role="desk1", username="d1", subject="Acme", related_reference=None, related_amount=None,
                assigned_to="d1", due_date="2026-10-01", priority="HIGH", reason="", notes="",
            )

    def test_update_performance_task_cannot_touch_a_collection_task(self, monkeypatch, tmp_path):
        task_store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        monkeypatch.setattr("agent_core.quotation_followup.followup_task_store.get_followup_task_store", lambda: task_store)
        from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK

        collection_task = task_store.create_task(
            quote_no=None, customer_name="Acme", customer_key="acme", assigned_to="desk3",
            due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
            username="d3", role="desk3", task_type=COLLECTION_TASK,
        )
        from services.business_performance_service import update_performance_task

        with pytest.raises(KeyError):
            update_performance_task(collection_task.task_id, "md", "boss", status="COMPLETED")

    def test_get_overview_composes_pipeline_collection_stock_margin_freshness(self, monkeypatch, tmp_path):
        from services import business_performance_service as svc

        monkeypatch.setattr(svc, "_quotation_pipeline_summary", lambda: {"generated_for_date": "2026-09-30", "total_active": 5, "pending": 1, "nearing_expiry": 0, "expired_unresolved": 2, "accepted_awaiting_conversion": 1, "converted": 1, "source_modules": []})
        monkeypatch.setattr(svc, "_collection_status_summary", lambda role: {"number_of_customers_with_outstanding": 10, "daily_status": {}, "open_collection_tasks": 2, "source_modules": []})
        monkeypatch.setattr(svc, "_stock_position_summary", lambda role: {"status": "success", "alert_count": 3, "health_summary": {}, "source_modules": []})
        monkeypatch.setattr(svc, "_gross_margin_summary", lambda role: {"status": "ESTIMATED", "display_value": "12.0% (ESTIMATED)"})
        monkeypatch.setattr(svc, "_freshness_summary", lambda: {"sales_data.xlsx": "FRESH"})
        monkeypatch.setattr(
            "agent_core.business_performance.period_comparison.compute_sales_period_comparison",
            lambda role: {"status": "DATA_NOT_AVAILABLE", "reason": "test"},
        )
        monkeypatch.setattr(
            "agent_core.business_performance.driver_analysis.compute_sales_drivers",
            lambda role, comparison=None: {"status": "DATA_NOT_AVAILABLE", "reason": "test"},
        )

        overview = svc.get_overview("md")
        assert overview["quotation_pipeline"]["total_active"] == 5
        assert overview["collection_status"]["open_collection_tasks"] == 2
        assert overview["stock_position"]["alert_count"] == 3
        assert overview["gross_margin"]["status"] == "ESTIMATED"
        assert overview["freshness"] == {"sales_data.xlsx": "FRESH"}
        assert any("Sales period comparison unavailable" in note for note in overview["limitations"])


# ---------------------------------------------------------------------------
# llm/tools.py — Command Center Q&A tool
# ---------------------------------------------------------------------------


class TestBusinessPerformanceTool:
    def test_tool_is_registered_and_role_gated_md_only(self):
        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_ROLE_REQUIREMENTS, is_tool_allowed

        assert "get_business_performance" in AGENT_CORE_TOOL_EXECUTORS
        assert TOOL_ROLE_REQUIREMENTS["get_business_performance"] == ("md",)
        assert is_tool_allowed("get_business_performance", "md") is True
        assert is_tool_allowed("get_business_performance", "desk1") is False

    def test_tool_reports_unauthorized_without_raising(self):
        from agent_core.llm.tools import tool_get_business_performance

        result = tool_get_business_performance({}, "desk3")
        assert result["status"] == "UNAUTHORIZED"

    def test_tool_returns_real_comparison_and_driver_data(self, monkeypatch):
        from agent_core.llm import tools as tools_mod

        monkeypatch.setattr(
            "agent_core.business_performance.period_comparison.compute_sales_period_comparison",
            lambda role: {"status": "AVAILABLE", "revenue_comparison": {"latest_revenue": 100}, "compared_years": {"from": "a", "to": "b"}, "freshness_warning": None},
        )
        monkeypatch.setattr(
            "agent_core.business_performance.driver_analysis.compute_sales_drivers",
            lambda role, comparison=None: {"status": "AVAILABLE", "top_customer_drivers": [{"client": "X"}], "top_product_drivers": [], "correlation_disclaimer": "note"},
        )
        result = tools_mod.tool_get_business_performance({}, "md")
        assert result["status"] == "AVAILABLE"
        assert result["top_customer_drivers"] == [{"client": "X"}]
        assert result["correlation_disclaimer"] == "note"

    def test_business_intelligence_tool_still_excludes_raw_evidence_for_performance_insights_too(self, monkeypatch):
        """Phase 43 Requirement 11 (data minimization) excludes raw
        evidence/calculation_reason from every category, including Phase
        60's new BUSINESS_PERFORMANCE_ATTENTION — the LLM only ever sees
        the human-readable summary, never the internal structure. Answering
        'what evidence supports X' is expected to come from `summary`
        (which already states the real figures), not a raw evidence dump —
        see tests/test_phase43_llm_evaluation_security.py::
        test_business_intelligence_excludes_raw_evidence_field."""
        from agent_core.llm import tools as tools_mod

        monkeypatch.setattr(
            "agent_core.business_intelligence.service.management_business_intelligence",
            lambda role: {
                "status": "OBSERVED", "total_insights": 1, "counts_by_category": {}, "counts_by_severity": {},
                "tally_status": "TALLY_NOT_CONNECTED", "identity_summary": {},
                "what_needs_attention": [{
                    "insight_id": "i1", "issue_key": "k1", "category": "BUSINESS_PERFORMANCE_ATTENTION",
                    "title": "Acme — revenue decreased 50.0%", "summary": "Revenue from Acme decreased between the compared fiscal years.",
                    "severity": "HIGH", "data_quality": "SUFFICIENT",
                    "evidence": {"client": "Acme", "change_pct": -50.0}, "calculation_reason": "real diff", "source_modules": ["x"],
                }],
            },
        )
        result = tools_mod.tool_get_business_intelligence({}, "md")
        item = result["what_needs_attention"][0]
        assert "evidence" not in item
        assert "calculation_reason" not in item
        assert item["summary"] == "Revenue from Acme decreased between the compared fiscal years."


# ---------------------------------------------------------------------------
# executive_pdf.py — Section 8
# ---------------------------------------------------------------------------


class TestExecutivePdf:
    def test_generates_non_empty_pdf_bytes(self):
        from agent_core.business_performance.executive_pdf import ExecutiveSummaryPDF

        overview = {
            "sales": {"status": "AVAILABLE", "revenue_comparison": {"latest_period": "2025-26", "latest_revenue": 100, "previous_period": "2024-25", "previous_revenue": 80, "change_pct": 25.0}},
            "drivers": {"status": "AVAILABLE", "total_revenue_change": 20, "top_customer_drivers": [], "top_product_drivers": [], "correlation_disclaimer": "note", "evidence_note": "note2"},
            "quotation_pipeline": {"total_active": 5, "accepted_awaiting_conversion": 1, "converted": 1, "expired_unresolved": 2},
            "collection_status": {"number_of_customers_with_outstanding": 10, "open_collection_tasks": 2},
            "stock_position": {"alert_count": 3},
            "gross_margin": {"status": "ESTIMATED", "display_value": "12.0% (ESTIMATED)"},
            "freshness": {"sales_data.xlsx": "FRESH"},
            "limitations": ["Test limitation."],
        }
        pdf_bytes = ExecutiveSummaryPDF().generate_executive_summary(overview, "30 Sep 2026")
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 500
        assert pdf_bytes[:4] == b"%PDF"

    def test_handles_unavailable_sales_and_drivers_without_crashing(self):
        from agent_core.business_performance.executive_pdf import ExecutiveSummaryPDF

        overview = {
            "sales": {"status": "DATA_NOT_AVAILABLE", "reason": "no data"},
            "drivers": {"status": "DATA_NOT_AVAILABLE", "reason": "no data"},
            "quotation_pipeline": {}, "collection_status": {}, "stock_position": {}, "gross_margin": {},
            "freshness": {}, "limitations": [],
        }
        pdf_bytes = ExecutiveSummaryPDF().generate_executive_summary(overview, "30 Sep 2026")
        assert pdf_bytes[:4] == b"%PDF"
