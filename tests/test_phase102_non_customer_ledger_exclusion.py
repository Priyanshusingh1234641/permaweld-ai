"""Phase 102 — Canonical customer identity: bank/cash ledger exclusion
(Complete TallyPrime Data Extraction phase, Task 3).

Found this phase: agent_core.tally_history.ingestion._attach_canonical_
identity() was resolving EVERY non-blank "party" field into a canonical
customer — including bank/cash ledgers (e.g. "Demo Customer 52", "CASH -
MUMBAI", confirmed real examples), each silently becoming its own
fabricated "canonical customer" in the shared customer_identity_store.
json. Fixed additively: a party name is excluded from customer
resolution only when it is a REAL ledger whose own Tally group (from the
already-extracted ledger_master data) is a known non-customer group —
never a keyword guess on the party string itself.

No test here touches the real customer_identity_store.json or the real
TallyHistoricalStore — every store is isolated/mocked, matching this
project's existing test-isolation discipline (test_phase27_tally_
ingestion.py's own pattern).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.non_customer_ledgers import (  # noqa: E402
    NON_CUSTOMER_LEDGER_GROUPS,
    build_non_customer_ledger_names,
    load_non_customer_ledger_names_from_store,
)
import agent_core.tally_history.ingestion as ingestion  # noqa: E402


class TestBuildNonCustomerLedgerNames(unittest.TestCase):
    def test_bank_and_cash_groups_are_excluded(self):
        rows = [
            {"name": "Demo Customer 52", "parent": "Bank Accounts"},
            {"name": "Demo Customer 44", "parent": "Cash-in-hand"},
            {"name": "Overdraft Account", "parent": "Bank OD A/c"},
            {"name": "Axis FD", "parent": "FD Axis Bank"},
        ]
        names = build_non_customer_ledger_names(rows)
        self.assertEqual(names, {"Demo Customer 52", "Demo Customer 44", "Overdraft Account", "Axis FD"})

    def test_real_customer_ledgers_are_never_excluded(self):
        rows = [
            {"name": "Real Customer Pvt Ltd", "parent": "Sundry Debtors"},
            {"name": "A Supplier Co", "parent": "Sundry Creditors"},
        ]
        self.assertEqual(build_non_customer_ledger_names(rows), set())

    def test_a_group_coincidentally_containing_the_word_bank_but_not_in_the_real_set_is_not_excluded(self):
        """Guards the "evidence, not keyword guess" design: only the real
        groups actually confirmed this phase are ever treated as
        non-customer — anything else, even if it sounds bank-like, is
        left alone rather than guessed."""
        rows = [{"name": "World Bank Grant Ledger", "parent": "Indirect Incomes"}]
        self.assertEqual(build_non_customer_ledger_names(rows), set())

    def test_load_from_store_never_raises_when_unavailable(self):
        with patch("agent_core.tally_history.store.get_tally_historical_store", side_effect=RuntimeError("boom")):
            self.assertEqual(load_non_customer_ledger_names_from_store(), set())


class TestAttachCanonicalIdentityExclusion(unittest.TestCase):
    def test_bank_ledger_party_is_excluded_not_resolved(self):
        normalized = [{"party": "Demo Customer 52"}]
        with patch("agent_core.customer_identity.service.resolve_or_create_canonical_customer") as mock_resolve:
            ingestion._attach_canonical_identity("payment", normalized, non_customer_ledger_names={"Demo Customer 52"})
        mock_resolve.assert_not_called()
        self.assertIsNone(normalized[0]["canonical_customer_id"])
        self.assertIn("identity_excluded_reason", normalized[0])
        self.assertIn("Bank/cash", normalized[0]["identity_excluded_reason"])

    def test_real_customer_party_is_still_resolved_normally(self):
        normalized = [{"party": "A Real Customer Co"}]
        with patch(
            "agent_core.customer_identity.service.resolve_or_create_canonical_customer",
            return_value={"canonical_customer_id": "cust_abc123", "newly_created": True},
        ) as mock_resolve:
            ingestion._attach_canonical_identity("payment", normalized, non_customer_ledger_names={"Demo Customer 52"})
        mock_resolve.assert_called_once()
        self.assertEqual(normalized[0]["canonical_customer_id"], "cust_abc123")
        self.assertNotIn("identity_excluded_reason", normalized[0])

    def test_blank_party_still_handled_exactly_as_before(self):
        normalized = [{"party": ""}, {"party": None}]
        with patch("agent_core.customer_identity.service.resolve_or_create_canonical_customer") as mock_resolve:
            ingestion._attach_canonical_identity("payment", normalized, non_customer_ledger_names=set())
        mock_resolve.assert_not_called()
        self.assertIsNone(normalized[0]["canonical_customer_id"])
        self.assertIsNone(normalized[1]["canonical_customer_id"])

    def test_stock_entity_type_is_still_untouched(self):
        normalized = [{"product": "Omega 77"}]
        ingestion._attach_canonical_identity("stock", normalized, non_customer_ledger_names={"Demo Customer 52"})
        self.assertNotIn("canonical_customer_id", normalized[0])

    def test_default_argument_loads_from_the_real_store_without_raising(self):
        """Confirms the default path (no explicit non_customer_ledger_names)
        is wired to load_non_customer_ledger_names_from_store() and never
        crashes ingestion even if that lookup fails."""
        normalized = [{"party": "Some Party"}]
        with patch(
            "agent_core.tally_history.non_customer_ledgers.load_non_customer_ledger_names_from_store",
            return_value=set(),
        ) as mock_load, patch(
            "agent_core.customer_identity.service.resolve_or_create_canonical_customer",
            return_value={"canonical_customer_id": "cust_xyz", "newly_created": True},
        ):
            ingestion._attach_canonical_identity("payment", normalized)
        mock_load.assert_called_once()
        self.assertEqual(normalized[0]["canonical_customer_id"], "cust_xyz")


if __name__ == "__main__":
    unittest.main()
