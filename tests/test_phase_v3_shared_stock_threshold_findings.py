"""MASTER TASK v3, Item 8d (2026-11-10) — consolidated duplicate alert
logic. InventoryAgent._check_low_stock() and BusinessMonitoringAgent.
_check_inventory() each independently computed the exact same
out_of_stock_high/low_stock_elevated threshold rule (confirmed
byte-identical except BusinessMonitoringAgent's own "signal" bookkeeping
key) — both now call agent_core.agents._shared_inventory_data::
stock_count_threshold_findings() instead of keeping their own copy.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.agents._shared_inventory_data import stock_count_threshold_findings
from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS


class TestStockCountThresholdFindings(unittest.TestCase):
    def test_below_both_thresholds_is_no_findings(self):
        self.assertEqual(stock_count_threshold_findings(low_stock=0, out_of_stock=0), [])

    def test_out_of_stock_threshold_produces_exactly_one_finding(self):
        findings = stock_count_threshold_findings(low_stock=0, out_of_stock=DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD)
        self.assertEqual(len(findings), 1)
        f = findings[0]
        self.assertEqual(f["type"], "out_of_stock_high")
        self.assertEqual(f["severity"], "high")
        self.assertEqual(f["value"], DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD)
        self.assertEqual(f["threshold"], DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD)
        self.assertNotIn("signal", f)  # caller-specific bookkeeping, not this rule's job

    def test_low_stock_threshold_produces_exactly_one_finding(self):
        findings = stock_count_threshold_findings(low_stock=DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD, out_of_stock=0)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["type"], "low_stock_elevated")
        self.assertEqual(findings[0]["severity"], "medium")

    def test_out_of_stock_takes_priority_over_low_stock_never_both(self):
        """Mirrors the original if/elif in both callers — out-of-stock
        being true must never also report low-stock separately."""
        findings = stock_count_threshold_findings(
            low_stock=DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD,
            out_of_stock=DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD,
        )
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["type"], "out_of_stock_high")

    def test_message_wording_is_fixed_and_reused_by_both_agents(self):
        findings = stock_count_threshold_findings(low_stock=0, out_of_stock=5)
        self.assertEqual(findings[0]["message"], "5 products are fully out of stock.")


class TestBothAgentsDelegateToTheSameSharedRule(unittest.TestCase):
    """Regression guard: the two real call sites must each still produce
    their OWN expected output shape (InventoryAgent: no 'signal' key;
    BusinessMonitoringAgent: a 'signal': 'inventory' key added on top),
    both backed by the identical underlying rule — proving the
    consolidation preserved each caller's exact prior behavior."""

    def test_inventory_agent_check_low_stock_matches_the_shared_rule_exactly(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_result import RiskLevel

        summary = {"low_stock": 0, "out_of_stock": DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD}
        findings, risk = InventoryAgent._check_low_stock(summary, [], RiskLevel.LOW)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["type"], "out_of_stock_high")
        self.assertNotIn("signal", findings[0])
        self.assertEqual(risk, RiskLevel.HIGH)

    def test_business_monitoring_agent_check_inventory_adds_its_own_signal_key(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_result import RiskLevel
        from unittest.mock import patch

        agent = BusinessMonitoringAgent()
        stock = {"total_products": 10, "low_stock": 0, "out_of_stock": DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD}
        with patch("agent_core.agents._shared_financial_data.load_stock_summary", return_value=stock):
            findings: list[dict] = []
            risk = agent._check_inventory({}, findings, [], [], [])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["type"], "out_of_stock_high")
        self.assertEqual(findings[0]["signal"], "inventory")
        self.assertEqual(risk, RiskLevel.HIGH)

    def test_identical_counts_produce_the_same_type_severity_and_message_on_both_agents(self):
        """The actual duplication-elimination proof: feed both agents the
        SAME counts and confirm their findings agree on type/severity/
        message (differing only by BusinessMonitoringAgent's own 'signal'
        key) — if either agent ever drifted back to its own copy of this
        rule, this test would catch the divergence."""
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_result import RiskLevel
        from unittest.mock import patch

        summary = {"low_stock": DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD, "out_of_stock": 0}
        inv_findings, _ = InventoryAgent._check_low_stock(summary, [], RiskLevel.LOW)

        agent = BusinessMonitoringAgent()
        bm_findings: list[dict] = []
        with patch("agent_core.agents._shared_financial_data.load_stock_summary", return_value=summary):
            agent._check_inventory({}, bm_findings, [], [], [])

        self.assertEqual(inv_findings[0]["type"], bm_findings[0]["type"])
        self.assertEqual(inv_findings[0]["severity"], bm_findings[0]["severity"])
        self.assertEqual(inv_findings[0]["message"], bm_findings[0]["message"])
        self.assertEqual(inv_findings[0]["value"], bm_findings[0]["value"])


if __name__ == "__main__":
    unittest.main()
