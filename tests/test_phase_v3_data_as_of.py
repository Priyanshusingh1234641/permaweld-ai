"""MASTER TASK v3 — data-as-of labelling.

get_tally_data_as_of_date() against an isolated tmp_path store only —
never the real one.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.store import TallyHistoricalStore


class TestGetTallyDataAsOfDate(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = TallyHistoricalStore(store_dir=self._tmp.name)
        patcher = patch("agent_core.tally_history.data_as_of.get_tally_historical_store", return_value=self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _append(self, entity_type, rows):
        keys = [compute_stable_key(entity_type, r) for r in rows]
        self.store.append_records(entity_type, rows, keys)

    def test_empty_store_returns_none(self):
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
        self.assertIsNone(get_tally_data_as_of_date())

    def test_returns_the_single_latest_date_across_one_entity_type(self):
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
        self._append("sales", [
            {"date": "2024-04-01", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100},
            {"date": "2025-07-15", "voucher_no": "2", "party": "B", "vch_type": "Sales", "amount": 200},
        ])
        self.assertEqual(get_tally_data_as_of_date(), "2025-07-15")

    def test_returns_the_max_across_multiple_voucher_types(self):
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
        self._append("sales", [{"date": "2025-07-15", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100}])
        self._append("receipt", [{"date": "2025-07-23", "voucher_no": "2", "party": "B", "vch_type": "Receipt", "amount": 200}])
        self._append("journal", [{"date": "2024-04-01", "voucher_no": "3", "party": "C", "vch_type": "Journal", "amount": 300}])
        self.assertEqual(get_tally_data_as_of_date(), "2025-07-23")

    def test_master_data_and_snapshots_are_ignored_not_counted_as_voucher_activity(self):
        """A stock/ledger_outstanding/stock_item_current snapshot's own
        date reflects when it was READ, not a real transaction — must
        never be mistaken for "latest business activity"."""
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
        self._append("sales", [{"date": "2025-07-15", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100}])
        self._append("stock", [{"product": "X", "quantity": 1, "rate": 1, "value": 1, "as_on_date": "20261104"}])
        self._append("ledger_master", [{"name": "X", "parent": "Sundry Debtors"}])
        self.assertEqual(get_tally_data_as_of_date(), "2025-07-15")


if __name__ == "__main__":
    unittest.main()
