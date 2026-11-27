"""Direct regression guard for a historical fastapi_task.log incident:
'MonitoringThresholds' object has no attribute 'CUSTOMER_INACTIVITY_DAYS'.

Confirmed (2026-11-27) to already be fixed in source — the field was added
in commit 6cce097 (Phase 65, 2026-10-02) and the log entries predate that
restart. This test exists so a future removal/rename of the field fails
here directly, rather than only being caught indirectly via
test_phase65_proactive_intelligence.py's classify_customer_activity() tests.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS, MonitoringThresholds


class MonitoringThresholdsCustomerInactivityTests(unittest.TestCase):
    def test_default_thresholds_has_customer_inactivity_days(self):
        self.assertEqual(DEFAULT_THRESHOLDS.CUSTOMER_INACTIVITY_DAYS, 90)

    def test_fresh_instance_has_customer_inactivity_days(self):
        # Guards against the exact AttributeError seen in the log: a fresh
        # MonitoringThresholds() must expose this field, not just the
        # pre-built DEFAULT_THRESHOLDS singleton.
        self.assertTrue(hasattr(MonitoringThresholds(), "CUSTOMER_INACTIVITY_DAYS"))
        self.assertEqual(MonitoringThresholds().CUSTOMER_INACTIVITY_DAYS, 90)


if __name__ == "__main__":
    unittest.main()
