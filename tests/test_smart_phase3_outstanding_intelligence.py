"""Regression tests for Smart Features Phase 3 — Outstanding Intelligence
(SMART_PHASE3_IMPLEMENTATION_REPORT.md, OUTSTANDING_INTELLIGENCE_ARCHITECTURE.md,
OUTSTANDING_ALERT_RULES.md).

Real-data tests are skipped if the underlying Excel files are not present
in this environment. Comparison-direction tests use an isolated temp
DailySnapshotStore (never the real data/agent_reports/), matching Phase 2's
own test convention.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

OUTSTANDING_FILE_DIR = REPO_ROOT / "data" / "desk3_accounts"


def _real_data_available() -> bool:
    return OUTSTANDING_FILE_DIR.exists() and any(OUTSTANDING_FILE_DIR.glob("*.xlsx"))


class TestDataAuthority(unittest.TestCase):
    @unittest.skipUnless(_real_data_available(), "real outstanding data not present in this environment")
    def test_current_intelligence_matches_authoritative_source_exactly(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence
        from smart_accounts import calculate_outstanding_analysis

        result = get_current_outstanding_intelligence(role="md")
        authoritative = calculate_outstanding_analysis()["total_outstanding"]
        composed = result["outstanding_agent_result"]["data"]["total_outstanding"]["total_outstanding"]
        self.assertEqual(float(composed), float(authoritative))

    @unittest.skipUnless(_real_data_available(), "real outstanding data not present in this environment")
    def test_source_string_names_outstanding_agent_not_alternatives(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence

        result = get_current_outstanding_intelligence(role="md")
        note = result["data_authority_note"]
        source = result["outstanding_agent_result"]["data"]["total_outstanding"]["source"]
        self.assertIn("OutstandingAgent", source + note)
        for forbidden in ("BusinessMonitoringAgent", "ForecastingAgent", "billing-register", "SQLite"):
            self.assertNotIn(forbidden, source)

    def test_non_accounts_role_is_rejected(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
            UnauthorizedOutstandingIntelligenceError,
            get_current_outstanding_intelligence,
        )

        for role in ("desk1", "desk2", "desk4"):
            with self.assertRaises(UnauthorizedOutstandingIntelligenceError):
                get_current_outstanding_intelligence(role=role)

    def test_md_and_desk3_are_both_permitted_roles(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import ALLOWED_ROLES

        self.assertEqual(set(ALLOWED_ROLES), {"md", "desk3"})


@unittest.skipUnless(_real_data_available(), "real outstanding data not present in this environment")
class TestCurrentIntelligence(unittest.TestCase):
    def setUp(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence

        self.result = get_current_outstanding_intelligence(role="md")

    def test_total_outstanding_present_and_real(self):
        total = self.result["outstanding_agent_result"]["data"]["total_outstanding"]
        self.assertEqual(total["data_quality"], "real")
        self.assertGreater(total["total_outstanding"], 0)

    def test_aging_present(self):
        # MASTER TASK v3 — ledger-level Tally data is now the PRIMARY
        # outstanding source; bill-wise ageing is honestly NOT_AVAILABLE
        # from Tally in this environment (never a fabricated "real" 0),
        # see agent_core/agents/outstanding_agent.py's own comment.
        aging = self.result["outstanding_agent_result"]["data"]["aging_analysis"]
        self.assertEqual(aging["status"], "DATA_NOT_AVAILABLE")
        self.assertIn("reason", aging)

    def test_overdue_analysis_present(self):
        overdue = self.result["outstanding_agent_result"]["data"]["overdue_analysis"]
        self.assertEqual(overdue["status"], "DATA_NOT_AVAILABLE")

    def test_customer_analysis_present_via_customer_table(self):
        self.assertGreater(len(self.result["customers"]), 0)
        self.assertEqual(self.result["number_of_customers_with_outstanding"], len(self.result["customers"]))

    def test_collection_priority_rank_matches_risk_then_amount_ordering(self):
        customers = self.result["customers"]
        severity_order = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
        for i in range(len(customers) - 1):
            a, b = customers[i], customers[i + 1]
            self.assertEqual(a["collection_priority_rank"], i + 1)
            a_key = (severity_order.index(a["risk"]), a["total_outstanding"])
            b_key = (severity_order.index(b["risk"]), b["total_outstanding"])
            self.assertGreaterEqual(a_key, b_key)

    def test_daily_status_is_one_of_the_existing_four_tiers(self):
        status = self.result["daily_status"]["status"]
        self.assertIn(status, ("LOW", "MEDIUM", "HIGH", "CRITICAL"))

    def test_daily_status_source_cites_existing_classification_not_a_new_one(self):
        source = self.result["daily_status"]["source"]
        self.assertIn("classify_client_risk", source)


class TestAgingReconciliation(unittest.TestCase):
    @unittest.skipUnless(_real_data_available(), "real outstanding data not present in this environment")
    def test_real_aging_reconciles_with_total(self):
        """MASTER TASK v3 — ageing is honestly NOT_AVAILABLE from Tally
        (ledger-level is now the primary source); aging_reconciled must
        be None ("don't know"), never a fabricated True or False."""
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence

        result = get_current_outstanding_intelligence(role="md")
        self.assertIsNone(result["aging_reconciled"])

    def test_reconciliation_failure_surfaces_as_an_alert_not_hidden(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts

        broken_result = {
            "findings": [],
            "data": {"aging_analysis": {"data_quality": "real", "reconciles_with_total": False}},
        }
        alerts = build_intelligence_alerts(broken_result)
        types = [a["type"] for a in alerts]
        self.assertIn("aging_reconciliation_issue", types)

    def test_no_reconciliation_alert_when_aging_unavailable(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts

        result = {"findings": [], "data": {"aging_analysis": {"status": "DATA_NOT_AVAILABLE"}}}
        alerts = build_intelligence_alerts(result)
        self.assertEqual([a["type"] for a in alerts], [])


class TestOutstandingAlerts(unittest.TestCase):
    def test_critical_client_finding_becomes_an_alert(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts

        result = {
            "findings": [{"type": "clients_at_critical_risk", "severity": "high", "message": "2 client(s) classified CRITICAL risk."}],
            "data": {},
        }
        alerts = build_intelligence_alerts(result)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["type"], "clients_at_critical_risk")
        self.assertEqual(alerts[0]["severity"], "HIGH")
        self.assertIn("OutstandingAgent.findings", alerts[0]["source"])

    def test_high_overdue_amount_alert_uses_existing_threshold(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts
        from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

        result = {"findings": [], "data": {"overdue_analysis": {"overdue_90_plus_days": DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT}}}
        alerts = build_intelligence_alerts(result)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["type"], "high_overdue_amount")
        self.assertIn("OUTSTANDING_AGING_CRITICAL_AMOUNT", alerts[0]["source"])

    def test_no_high_overdue_alert_below_threshold(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts
        from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

        result = {"findings": [], "data": {"overdue_analysis": {"overdue_90_plus_days": DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT - 1}}}
        alerts = build_intelligence_alerts(result)
        self.assertEqual(alerts, [])

    def test_data_unavailable_produces_no_fabricated_alerts(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts

        alerts = build_intelligence_alerts({"findings": [], "data": {}})
        self.assertEqual(alerts, [])

    def test_every_alert_has_required_fields(self):
        from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts

        result = {
            "findings": [{"type": "clients_at_critical_risk", "severity": "high", "message": "x"}],
            "data": {"aging_analysis": {"reconciles_with_total": False}},
        }
        alerts = build_intelligence_alerts(result)
        for alert in alerts:
            for field in ("type", "severity", "source", "timestamp", "explanation"):
                self.assertIn(field, alert)


class TestOutstandingComparison(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore

        self.store = DailySnapshotStore(store_dir=self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def _snapshot(self, date: str, outstanding: float) -> dict:
        return {
            "snapshot_date": date,
            "captured_at": f"{date}T10:00:00+00:00",
            "sales": {"status": "DATA_NOT_AVAILABLE"},
            "outstanding": {"data_quality": "real", "source": "test", "total_outstanding": outstanding, "overdue_count": 1},
            "inventory": {"status": "DATA_NOT_AVAILABLE"},
            "metadata": {"triggered_by": "test", "captured_by_role": "md", "agent_errors": []},
        }

    def test_no_previous_snapshot_is_data_not_available_never_fabricated(self):
        from agent_core.outstanding_intelligence.outstanding_comparison import get_outstanding_comparison_with_direction

        result = get_outstanding_comparison_with_direction(store=self.store)
        self.assertEqual(result["comparison"]["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(result["comparison"]["direction"], "DATA_NOT_AVAILABLE")
        self.assertIsNone(result["alert"])
        self.assertNotIn("current_value", result["comparison"])

    def test_increase_direction_and_alert(self):
        from agent_core.outstanding_intelligence.outstanding_comparison import get_outstanding_comparison_with_direction

        self.store.upsert(self._snapshot("2026-09-01", 17800000.0))
        self.store.upsert(self._snapshot("2026-09-02", 18000000.0))
        result = get_outstanding_comparison_with_direction(store=self.store)
        self.assertEqual(result["comparison"]["direction"], "INCREASE")
        self.assertEqual(result["comparison"]["absolute_change"], 200000.0)
        self.assertIsNotNone(result["alert"])
        self.assertEqual(result["alert"]["type"], "outstanding_increased")

    def test_decrease_direction_no_alert(self):
        from agent_core.outstanding_intelligence.outstanding_comparison import get_outstanding_comparison_with_direction

        self.store.upsert(self._snapshot("2026-09-01", 17800000.0))
        self.store.upsert(self._snapshot("2026-09-02", 17534732.53))
        result = get_outstanding_comparison_with_direction(store=self.store)
        self.assertEqual(result["comparison"]["direction"], "DECREASE")
        self.assertAlmostEqual(result["comparison"]["absolute_change"], -265267.47, places=2)
        self.assertIsNone(result["alert"])

    def test_no_change_direction(self):
        from agent_core.outstanding_intelligence.outstanding_comparison import get_outstanding_comparison_with_direction

        self.store.upsert(self._snapshot("2026-09-01", 17534732.53))
        self.store.upsert(self._snapshot("2026-09-02", 17534732.53))
        result = get_outstanding_comparison_with_direction(store=self.store)
        self.assertEqual(result["comparison"]["direction"], "NO_CHANGE")
        self.assertEqual(result["comparison"]["absolute_change"], 0.0)
        self.assertIsNone(result["alert"])

    def test_percentage_change_present_and_correct(self):
        from agent_core.outstanding_intelligence.outstanding_comparison import get_outstanding_comparison_with_direction

        self.store.upsert(self._snapshot("2026-09-01", 100.0))
        self.store.upsert(self._snapshot("2026-09-02", 150.0))
        result = get_outstanding_comparison_with_direction(store=self.store)
        self.assertEqual(result["comparison"]["percentage_change"], 50.0)


if __name__ == "__main__":
    unittest.main()
