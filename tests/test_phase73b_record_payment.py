"""Phase 73B — AI-Reachable WRITE Action: Record a Received Payment.

Every test below uses an ISOLATED temp Excel file (never the real
data/desk3_accounts/outstanding_entries.xlsx) and an isolated
SendConfirmationStore instance (never the process-wide default) —
mirroring the exact isolation pattern tests/test_phase64_automation_
center.py's own isolated_automation_stores fixture already established
for control_automation. persist_activity_log() is also patched to a
recording stub so these tests never touch the real
data/agent_reports/agent_activity_log.json either.

NO test in this file writes to any real business-data file. This is a
hard requirement for this phase (see PHASE73A's own lesson about this
exact log file, and this phase's own explicit "do not perform any real
write to production outstanding_entries.xlsx during... automated
testing" instruction).

Follows the exact import/sys.path convention tests/test_phase71_
quotation_invoice_tools.py already established for reaching
routers.ai_chat / routers.data_entry from a top-level test.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402

VERIFIED_ABC = {
    "resolved": True,
    "canonical_customer_id": "cust_abc",
    "display_name": "ABC Engineers",
    "match_names": {"abc engineers"},
}


# ---------------------------------------------------------------------------
# Role-gating — the central allowlist tests (mirrors test_phase71's own
# TestRoleGating exactly).
# ---------------------------------------------------------------------------
class TestRoleGating(unittest.TestCase):
    def test_record_payment_received_matches_the_real_outstanding_update_route_roles(self):
        for role in ("md", "desk3"):
            self.assertTrue(llm_tools.is_tool_allowed("record_payment_received", role), role)
        for role in ("desk1", "desk2", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("record_payment_received", role), role)

    def test_tool_is_advertised_in_tool_schemas(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        self.assertIn("record_payment_received", names)

    def test_arbitrary_tool_name_variant_still_rejected(self):
        for role in ("md", "desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("record_payment_received_unlimited", role))


# ---------------------------------------------------------------------------
# Isolation fixture — mirrors isolated_automation_stores exactly: real
# stores/files are never touched, nothing underlying is ever really
# invoked outside the temp path.
# ---------------------------------------------------------------------------
@pytest.fixture
def isolated_payment_env(tmp_path, monkeypatch):
    from agent_core.communication.send_confirmation import SendConfirmationStore
    import routers.data_entry as data_entry

    isolated_file = str(tmp_path / "outstanding_entries_TEST.xlsx")
    confirm_store = SendConfirmationStore()
    logged: list[dict] = []

    monkeypatch.setattr("agent_core.communication.send_confirmation.get_send_confirmation_store", lambda: confirm_store)
    monkeypatch.setattr(data_entry, "OUTSTANDING_ENTRIES_FILE", isolated_file)

    def _fake_persist_activity_log(log, *args, **kwargs):
        logged.append(log.to_dict())
        return Path(isolated_file).with_suffix(".activity.json")

    monkeypatch.setattr("agent_core.integrations.activity_logging.persist_activity_log", _fake_persist_activity_log)

    return {"file": isolated_file, "confirm": confirm_store, "logged": logged}


def _propose(args: dict, role: str = "md", username: str = "priya") -> dict:
    from routers.ai_chat import _tool_record_payment_received

    return _tool_record_payment_received(args, role, username)


def _confirm(args: dict, token: str, role: str = "md", username: str = "priya") -> dict:
    return _propose({**args, "confirmation_token": token}, role, username)


VALID_ARGS = {
    "customer_name": "ABC Engineers",
    "amount_received": 50000,
    "payment_date": "2026-10-06",
    "invoice_no": "INV-100",
    "payment_mode": "NEFT",
    "transaction_no": "TXN1",
    "remarks": "via chat",
}


def _row_count(xlsx_path: str) -> int:
    import os

    import openpyxl

    if not os.path.exists(xlsx_path):
        return 0
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb["Payment Updates"]
    return len([r for r in ws.iter_rows(min_row=2, values_only=True) if r and r[1]])


# ---------------------------------------------------------------------------
# A. Unit tests
# ---------------------------------------------------------------------------
class TestProposeStep:
    def test_valid_proposal_issues_token_and_writes_nothing(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose(VALID_ARGS)
        assert result["status"] == "CONFIRMATION_REQUIRED"
        assert result["confirmation_token"]
        assert result["client_name"] == "ABC Engineers"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_invalid_customer_declines_honestly_no_token(self, isolated_payment_env):
        unmatched = {"resolved": False, "status": "UNMATCHED", "reason": "No existing VERIFIED customer record matches 'Nobody Ltd'."}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=unmatched):
            result = _propose({**VALID_ARGS, "customer_name": "Nobody Ltd"})
        assert result["status"] == "UNMATCHED"
        assert "confirmation_token" not in result
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_ambiguous_conflicting_customer_declines_honestly_no_token(self, isolated_payment_env):
        conflict = {"resolved": False, "status": "CONFLICT", "reason": "'ABC' matches more than one plausible existing customer."}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=conflict):
            result = _propose({**VALID_ARGS, "customer_name": "ABC"})
        assert result["status"] == "CONFLICT"
        assert "confirmation_token" not in result
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_invalid_amount_zero_rejected_before_any_token(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose({**VALID_ARGS, "amount_received": 0})
        assert result["status"] == "INVALID_AMOUNT"
        assert "confirmation_token" not in result

    def test_invalid_amount_negative_rejected(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose({**VALID_ARGS, "amount_received": -500})
        assert result["status"] == "INVALID_AMOUNT"

    def test_invalid_amount_non_numeric_rejected(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose({**VALID_ARGS, "amount_received": "a lot"})
        assert result["status"] == "INVALID_AMOUNT"

    def test_unauthorized_role_rejected_before_identity_resolution(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity") as mock_resolve:
            result = _propose(VALID_ARGS, role="desk1")
        assert result["status"] == "UNAUTHORIZED"
        mock_resolve.assert_not_called()
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_proposal_and_execution_both_audited(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            _confirm(VALID_ARGS, token)
        triggers = [entry["trigger"] for entry in isolated_payment_env["logged"]]
        assert triggers == ["propose", "execute"]
        for entry in isolated_payment_env["logged"]:
            assert token not in str(entry)  # the raw token must never be logged


# ---------------------------------------------------------------------------
# A/B. Token lifecycle tests
# ---------------------------------------------------------------------------
class TestTokenLifecycle:
    def test_token_is_single_use(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            first = _confirm(VALID_ARGS, token)
            second = _confirm(VALID_ARGS, token)
        assert first["status"] == "DONE"
        assert second["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert _row_count(isolated_payment_env["file"]) == 1

    def test_token_reuse_is_a_duplicate_confirmation_that_never_creates_a_second_row(self, isolated_payment_env):
        # Same scenario as single-use, framed as the "duplicate confirmation"
        # requirement explicitly: exactly one row, never two.
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            _confirm(VALID_ARGS, token)
            _confirm(VALID_ARGS, token)
            _confirm(VALID_ARGS, token)
        assert _row_count(isolated_payment_env["file"]) == 1

    def test_confirm_without_valid_token_never_writes(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _confirm(VALID_ARGS, "not-a-real-token")
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_token_expiry_never_executes(self, isolated_payment_env, monkeypatch):
        import time

        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            real_time = time.time
            monkeypatch.setattr(time, "time", lambda: real_time() + 601)  # past the 600s TTL
            result = _confirm(VALID_ARGS, token)
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_token_payload_tampering_amount_changed_rejected(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            result = _confirm({**VALID_ARGS, "amount_received": 99999}, token)
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_token_payload_tampering_customer_changed_rejected(self, isolated_payment_env):
        verified_other = {**VERIFIED_ABC, "display_name": "XYZ Pvt Ltd"}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=verified_other):
            result = _confirm({**VALID_ARGS, "customer_name": "XYZ Pvt Ltd"}, token)
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_token_payload_tampering_any_other_field_changed_rejected(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            result = _confirm({**VALID_ARGS, "remarks": "a different note"}, token)
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"

    def test_token_user_mismatch_rejected(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS, role="md", username="priya")["confirmation_token"]
            result = _confirm(VALID_ARGS, token, role="md", username="rajesh")
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_token_role_mismatch_rejected(self, isolated_payment_env):
        # desk3 is itself authorized, but a token issued under one
        # role|username key must not be consumable under a different one.
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS, role="md", username="priya")["confirmation_token"]
            result = _confirm(VALID_ARGS, token, role="desk3", username="priya")
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"


# ---------------------------------------------------------------------------
# B. Integration tests
# ---------------------------------------------------------------------------
class TestFullChain:
    def test_propose_confirm_execute_writes_exactly_one_row_with_proposed_values(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            proposal = _propose(VALID_ARGS)
            result = _confirm(VALID_ARGS, proposal["confirmation_token"])
        assert result["status"] == "DONE"
        assert result["reference"].startswith("PAY-")
        assert result["client_name"] == "ABC Engineers"
        assert result["amount_received"] == 50000
        assert _row_count(isolated_payment_env["file"]) == 1

    def test_backend_direct_call_bypassing_the_central_allowlist_is_still_rejected(self, isolated_payment_env):
        # Simulates is_tool_allowed() somehow not having been checked —
        # the tool's OWN internal role check (defense in depth) must still
        # reject a disallowed role, proving the Express requireRole fix
        # alone is not what protects the AI path.
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose(VALID_ARGS, role="desk4")
        assert result["status"] == "UNAUTHORIZED"
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_duplicate_confirmation_request_same_token_twice_writes_once(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            results = [_confirm(VALID_ARGS, token) for _ in range(3)]
        assert [r["status"] for r in results] == ["DONE", "CONFIRMATION_EXPIRED_OR_INVALID", "CONFIRMATION_EXPIRED_OR_INVALID"]
        assert _row_count(isolated_payment_env["file"]) == 1


# ---------------------------------------------------------------------------
# C. Data-integrity tests
# ---------------------------------------------------------------------------
class TestDataIntegrity:
    def test_pre_existing_rows_unchanged_after_a_new_confirmed_payment(self, isolated_payment_env):
        from routers.data_entry import _write_outstanding_entry

        _write_outstanding_entry("2026-09-01", "Pre-Existing Client", "INV-1", 1000.0, "Cash", "", "pre-existing", file_path=isolated_payment_env["file"])
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            _confirm(VALID_ARGS, token)

        import openpyxl

        wb = openpyxl.load_workbook(isolated_payment_env["file"], read_only=True, data_only=True)
        rows = [r for r in wb["Payment Updates"].iter_rows(min_row=2, values_only=True) if r and r[1]]
        assert len(rows) == 2
        assert rows[0][1] == "Pre-Existing Client"
        assert rows[0][3] == 1000.0  # untouched

    def test_failed_confirmation_causes_zero_writes(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            _propose(VALID_ARGS)
            _confirm(VALID_ARGS, "garbage-token")
        assert _row_count(isolated_payment_env["file"]) == 0

    def test_duplicate_request_cannot_create_duplicate_payment(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            token = _propose(VALID_ARGS)["confirmation_token"]
            _confirm(VALID_ARGS, token)
            _confirm(VALID_ARGS, token)
        assert _row_count(isolated_payment_env["file"]) == 1

    def test_the_real_production_file_is_never_touched_by_any_test_in_this_file(self):
        import os

        import routers.data_entry as data_entry

        # Sanity guard, not a functional test of the tool: confirms the
        # module-level constant this whole file depends tests against is
        # still pointed at the real path OUTSIDE the isolated_payment_env
        # fixture's monkeypatch scope (i.e. the patch is correctly scoped
        # and reverted by pytest after each test, never leaking).
        assert data_entry.OUTSTANDING_ENTRIES_FILE.endswith("outstanding_entries.xlsx")
        assert "TEST" not in data_entry.OUTSTANDING_ENTRIES_FILE
        assert os.path.basename(data_entry.OUTSTANDING_ENTRIES_FILE) == "outstanding_entries.xlsx"


# ---------------------------------------------------------------------------
# Advisory duplicate detection
# ---------------------------------------------------------------------------
class TestAdvisoryDuplicateDetection:
    def test_same_day_same_client_surfaces_a_warning_but_does_not_block(self, isolated_payment_env):
        from routers.data_entry import _write_outstanding_entry

        _write_outstanding_entry("2026-10-06", "ABC Engineers", "INV-99", 50000.0, "Cash", "", "earlier today", file_path=isolated_payment_env["file"])
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose(VALID_ARGS)  # same date, same amount as the pre-existing row
        assert result["status"] == "CONFIRMATION_REQUIRED"  # advisory only — never blocks
        assert result["possible_duplicate"] is True
        assert result["duplicate_warnings"]
        assert _row_count(isolated_payment_env["file"]) == 1  # still only the pre-existing row

    def test_no_prior_rows_reports_no_duplicate(self, isolated_payment_env):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose(VALID_ARGS)
        assert result["possible_duplicate"] is False
        assert result["duplicate_warnings"] == []

    def test_different_client_same_amount_is_not_flagged(self, isolated_payment_env):
        from routers.data_entry import _write_outstanding_entry

        _write_outstanding_entry("2026-10-06", "Totally Different Client", "INV-1", 50000.0, "Cash", "", "", file_path=isolated_payment_env["file"])
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC):
            result = _propose(VALID_ARGS)
        assert result["possible_duplicate"] is False

    def test_duplicate_check_function_fails_open_never_raises(self, isolated_payment_env):
        from routers.data_entry import _check_duplicate_outstanding

        # A nonexistent file / corrupt path must never crash the proposal.
        result = _check_duplicate_outstanding("Anyone", "2026-10-06", 100.0, file_path="Z:\\does\\not\\exist.xlsx")
        assert result == {"found": False, "messages": []}


# ---------------------------------------------------------------------------
# Existing manual outstanding-update behaviour — verified BEFORE claiming
# it is preserved, per this phase's own explicit instruction.
# ---------------------------------------------------------------------------
class TestExistingManualBehaviourPreserved:
    def test_manual_route_still_writes_the_identical_row_shape(self, tmp_path, monkeypatch):
        import routers.data_entry as data_entry

        isolated_file = str(tmp_path / "outstanding_entries_MANUAL_TEST.xlsx")
        monkeypatch.setattr(data_entry, "OUTSTANDING_ENTRIES_FILE", isolated_file)

        from datetime import date

        body = data_entry.OutstandingUpdateEntry(
            payment_date=date(2026, 10, 6), client_name="Manual Client", invoice_no="INV-7",
            amount_received=12345.0, payment_mode="UPI", transaction_no="TXN-M", remarks="manual form",
        )
        result = data_entry.outstanding_update(body)
        assert result == {"status": "ok"}
        assert _row_count(isolated_file) == 1

    def test_manual_route_still_rejects_missing_client_name_with_400(self, tmp_path, monkeypatch):
        import routers.data_entry as data_entry
        from fastapi import HTTPException

        monkeypatch.setattr(data_entry, "OUTSTANDING_ENTRIES_FILE", str(tmp_path / "x.xlsx"))
        from datetime import date

        body = data_entry.OutstandingUpdateEntry(payment_date=date(2026, 10, 6), client_name="", amount_received=100.0)
        with pytest.raises(HTTPException) as exc_info:
            data_entry.outstanding_update(body)
        assert exc_info.value.status_code == 400

    def test_manual_route_still_rejects_non_positive_amount_with_400(self, tmp_path, monkeypatch):
        import routers.data_entry as data_entry
        from fastapi import HTTPException

        monkeypatch.setattr(data_entry, "OUTSTANDING_ENTRIES_FILE", str(tmp_path / "x.xlsx"))
        from datetime import date

        body = data_entry.OutstandingUpdateEntry(payment_date=date(2026, 10, 6), client_name="Someone", amount_received=0.0)
        with pytest.raises(HTTPException) as exc_info:
            data_entry.outstanding_update(body)
        assert exc_info.value.status_code == 400


if __name__ == "__main__":
    unittest.main()
