"""Phase 77 — Purchase History UI.

Covers: the new OPEN_PURCHASE_HISTORY action type (Action Registry),
tool_get_purchase_history now attaching that ui_action on a real
OBSERVED result (never on NOT_AVAILABLE/unresolved), and the new
read-only REST endpoint (fastapi_service/routers/purchase_history.py)
that backs the new /purchase-history page — calling the EXACT same
shared get_purchase_history_for_party() the AI tool uses, never a
second implementation.

Every test uses isolated/mocked data — no real Tally connection, no
real file I/O, no business-data write. Follows the exact import/sys.path
convention tests/test_phase71_quotation_invoice_tools.py already
established for reaching routers.* from a top-level test.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402
from agent_core.llm.actions import (  # noqa: E402
    ACTION_PARAM_SCHEMA,
    build_ui_action,
    is_valid_ui_action,
)

VERIFIED_ABC = {
    "resolved": True,
    "canonical_customer_id": "cid_abc",
    "display_name": "ABC Engineers",
    "match_names": {"abc engineers"},
}

OBSERVED_RESULT = {
    "status": "OBSERVED",
    "canonical_customer_id": "cid_abc",
    "display_name": "ABC Engineers",
    "total_purchase_amount": 3500.0,
    "voucher_count": 2,
    "vouchers": [{"voucher_no": "PV-2", "date": "2026-10-01", "amount": 2500.0}, {"voucher_no": "PV-1", "date": "2026-09-01", "amount": 1000.0}],
    "last_tally_sync_at": "2026-10-07T00:00:00+00:00",
}

NOT_AVAILABLE_RESULT = {
    "status": "NOT_AVAILABLE",
    "reason": "No real Purchase vouchers have been recorded against ABC Engineers yet.",
    "canonical_customer_id": "cid_abc",
    "display_name": "ABC Engineers",
    "last_tally_sync_at": None,
}


# ---------------------------------------------------------------------------
# A. Action Registry — OPEN_PURCHASE_HISTORY
# ---------------------------------------------------------------------------
class TestOpenPurchaseHistoryActionType(unittest.TestCase):
    def test_registered_with_the_same_two_required_parameters_as_open_customer(self):
        self.assertIn("OPEN_PURCHASE_HISTORY", ACTION_PARAM_SCHEMA)
        self.assertEqual(ACTION_PARAM_SCHEMA["OPEN_PURCHASE_HISTORY"], frozenset({"canonical_customer_id", "display_name"}))

    def test_is_read_only(self):
        from agent_core.llm.actions import ACTION_RISK_LEVELS

        self.assertEqual(ACTION_RISK_LEVELS["OPEN_PURCHASE_HISTORY"], "READ_ONLY")

    def test_build_ui_action_succeeds_with_exactly_the_right_parameters(self):
        action = build_ui_action("OPEN_PURCHASE_HISTORY", {"canonical_customer_id": "cid_abc", "display_name": "ABC Engineers"})
        self.assertEqual(action, {"type": "OPEN_PURCHASE_HISTORY", "parameters": {"canonical_customer_id": "cid_abc", "display_name": "ABC Engineers"}, "risk_level": "READ_ONLY"})

    def test_build_ui_action_rejects_a_missing_parameter(self):
        self.assertIsNone(build_ui_action("OPEN_PURCHASE_HISTORY", {"canonical_customer_id": "cid_abc"}))

    def test_build_ui_action_rejects_an_extra_parameter(self):
        self.assertIsNone(build_ui_action("OPEN_PURCHASE_HISTORY", {"canonical_customer_id": "cid_abc", "display_name": "x", "extra": "y"}))

    def test_is_valid_ui_action_rejects_a_claimed_write_risk_level(self):
        self.assertFalse(is_valid_ui_action({"type": "OPEN_PURCHASE_HISTORY", "parameters": {"canonical_customer_id": "cid_abc", "display_name": "x"}, "risk_level": "WRITE"}))


# ---------------------------------------------------------------------------
# B. tool_get_purchase_history now attaches ui_action — only on OBSERVED
# ---------------------------------------------------------------------------
class TestToolAttachesPurchaseHistoryUiAction(unittest.TestCase):
    def test_observed_result_carries_the_correct_ui_action(self):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(OBSERVED_RESULT)):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_PURCHASE_HISTORY", "parameters": {"canonical_customer_id": "cid_abc", "display_name": "ABC Engineers"}, "risk_level": "READ_ONLY"})

    def test_not_available_result_never_carries_a_ui_action(self):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(NOT_AVAILABLE_RESULT)):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertNotIn("ui_action", result)

    def test_unresolved_identity_never_reaches_the_store_or_carries_a_ui_action(self):
        unmatched = {"resolved": False, "status": "UNMATCHED", "reason": "nope"}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=unmatched), \
             patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party") as mock_get:
            result = llm_tools.tool_get_purchase_history({"customer_name": "Nobody"}, "md")
        mock_get.assert_not_called()
        self.assertNotIn("ui_action", result)

    def test_result_still_contains_every_field_the_shared_function_returned(self):
        # Refactor regression guard: the tool must not drop or rename any
        # field the shared get_purchase_history_for_party() produces.
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(OBSERVED_RESULT)):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        for key, value in OBSERVED_RESULT.items():
            self.assertEqual(result[key], value)


# ---------------------------------------------------------------------------
# C. The new REST endpoint — same shared function, defense-in-depth role
# gate, honest identity decline — never a second implementation.
# ---------------------------------------------------------------------------
class TestPurchaseHistoryRestEndpoint(unittest.TestCase):
    def test_non_md_role_is_rejected_with_403_before_touching_any_data(self):
        from fastapi import HTTPException
        from routers.purchase_history import by_party

        with patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party") as mock_get:
            with self.assertRaises(HTTPException) as ctx:
                by_party(role="desk1", party="ABC Engineers")
        self.assertEqual(ctx.exception.status_code, 403)
        mock_get.assert_not_called()

    def test_md_role_with_a_verified_party_calls_the_exact_shared_function(self):
        from routers.purchase_history import by_party

        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(OBSERVED_RESULT)) as mock_get:
            result = by_party(role="md", party="ABC Engineers")
        mock_get.assert_called_once_with(VERIFIED_ABC)
        self.assertEqual(result["status"], "OBSERVED")

    def test_unresolved_party_returns_an_honest_status_not_a_500(self):
        from routers.purchase_history import by_party

        unmatched = {"resolved": False, "status": "UNMATCHED", "reason": "No existing VERIFIED customer record matches 'Nobody Ltd'."}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=unmatched):
            result = by_party(role="md", party="Nobody Ltd")
        self.assertEqual(result["status"], "UNMATCHED")

    def test_missing_party_and_canonical_id_returns_missing_input_not_a_crash(self):
        from routers.purchase_history import by_party

        result = by_party(role="md", party="", canonical_customer_id="")
        self.assertEqual(result["status"], "MISSING_INPUT")

    def test_endpoint_and_tool_produce_identical_output_for_the_same_identity(self):
        # Proves there is genuinely one implementation, not two that
        # could silently drift apart.
        from routers.purchase_history import by_party

        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.purchase_history.get_purchase_history_for_party", return_value=dict(OBSERVED_RESULT)):
            endpoint_result = by_party(role="md", party="ABC Engineers")
            tool_result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        for key in OBSERVED_RESULT:
            self.assertEqual(endpoint_result[key], tool_result[key])


if __name__ == "__main__":
    unittest.main()
