"""Phase 76 — Purchase History Intelligence + Automation Audit Logging.

Part A: get_purchase_history reads TallyHistoricalStore's EXISTING
"purchase" entity_type (Phase 27 ingestion, untouched by this phase) —
no second store, no new ingestion, no write. Every test below uses an
isolated TallyHistoricalStore pointed at a tempfile.TemporaryDirectory(),
mirroring tests/test_phase27_tally_ingestion.py's own established
isolation pattern — never the real data/tally_history/ store.

Part C: control_automation's chat/voice path now calls
persist_activity_log() exactly once per real execution attempt (never
for a mere propose, never twice). persist_activity_log() itself is
patched to a recording stub in every test here, so nothing in this file
ever touches the real data/agent_reports/agent_activity_log.json either.

NO test in this file performs a real Tally connection, a real payment
write, or touches outstanding_data.xlsx / outstanding_entries.xlsx.
"""
from __future__ import annotations

import sys
import tempfile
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
    "canonical_customer_id": "cid_abc",
    "display_name": "ABC Engineers",
    "match_names": {"abc engineers"},
}


def _purchase_record(voucher_no: str, date: str, amount: float, canonical_customer_id: str | None) -> dict:
    """Shaped exactly like normalize_voucher_rows() + _attach_canonical_
    identity()'s real output, wrapped the way TallyHistoricalStore.
    append_records()/list_all() actually store and return it."""
    return {
        "stable_record_key": f"purchase:{voucher_no}",
        "source": "tally",
        "entity_type": "purchase",
        "schema_version": 1,
        "ingested_at": "2026-10-07T00:00:00+00:00",
        "data": {
            "date": date,
            "voucher_no": voucher_no,
            "party": "ABC Engineers",
            "vch_type": "Purchase",
            "amount": amount,
            "canonical_customer_id": canonical_customer_id,
        },
    }


# ---------------------------------------------------------------------------
# Part A — Purchase History
# ---------------------------------------------------------------------------
class TestPurchaseHistoryFieldsDiscovered(unittest.TestCase):
    def test_returned_voucher_shape_contains_only_the_three_real_fields(self):
        """Regression guard against inventing a field — only voucher_no/
        date/amount exist in normalize_voucher_rows()'s own real output."""
        with tempfile.TemporaryDirectory() as tmp:
            from agent_core.tally_history.store import TallyHistoricalStore

            store = TallyHistoricalStore(store_dir=tmp)
            store.append_records("purchase", [_purchase_record("PV-1", "2026-10-01", 5000.0, "cid_abc")["data"]], ["k1"])
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
                 patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
                result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        voucher = result["vouchers"][0]
        self.assertEqual(set(voucher.keys()), {"voucher_no", "date", "amount"})


class TestPurchaseHistoryAggregation(unittest.TestCase):
    def _store_with(self, records: list[dict]):
        from agent_core.tally_history.store import TallyHistoricalStore

        tmp = tempfile.mkdtemp()
        store = TallyHistoricalStore(store_dir=tmp)
        for i, r in enumerate(records):
            store.append_records("purchase", [r["data"]], [f"k{i}"])
        return store

    def test_multiple_vouchers_one_customer_sum_and_count_correct(self):
        records = [
            _purchase_record("PV-1", "2026-09-01", 1000.0, "cid_abc"),
            _purchase_record("PV-2", "2026-10-01", 2500.0, "cid_abc"),
        ]
        store = self._store_with(records)
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["total_purchase_amount"], 3500.0)
        self.assertEqual(result["voucher_count"], 2)

    def test_most_recent_voucher_is_listed_first(self):
        records = [
            _purchase_record("PV-OLD", "2026-01-01", 100.0, "cid_abc"),
            _purchase_record("PV-NEW", "2026-10-01", 200.0, "cid_abc"),
        ]
        store = self._store_with(records)
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["vouchers"][0]["voucher_no"], "PV-NEW")

    def test_other_customers_vouchers_never_counted(self):
        records = [
            _purchase_record("PV-1", "2026-10-01", 1000.0, "cid_abc"),
            _purchase_record("PV-2", "2026-10-01", 9999.0, "cid_other"),
        ]
        store = self._store_with(records)
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["total_purchase_amount"], 1000.0)
        self.assertEqual(result["voucher_count"], 1)

    def test_bounded_to_20_most_recent_vouchers(self):
        records = [_purchase_record(f"PV-{i}", f"2026-01-{(i % 28) + 1:02d}", 10.0, "cid_abc") for i in range(30)]
        store = self._store_with(records)
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
             patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
            result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(len(result["vouchers"]), 20)
        self.assertEqual(result["voucher_count"], 30)  # the real total, even though the list is bounded


class TestPurchaseHistoryHonestUnavailability(unittest.TestCase):
    def test_zero_purchase_records_ever_ingested_reports_not_available_not_fabricated(self):
        from agent_core.tally_history.store import TallyHistoricalStore

        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
                 patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
                result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertNotIn("vouchers", result)

    def test_purchase_data_exists_but_not_for_this_customer_reports_not_available(self):
        from agent_core.tally_history.store import TallyHistoricalStore

        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            store.append_records("purchase", [_purchase_record("PV-1", "2026-10-01", 500.0, "cid_other")["data"]], ["k1"])
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
                 patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
                result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")

    def test_unresolved_customer_declines_honestly_without_touching_the_store(self):
        unmatched = {"resolved": False, "status": "UNMATCHED", "reason": "No existing VERIFIED customer record matches 'Nobody Ltd'."}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=unmatched):
            result = llm_tools.tool_get_purchase_history({"customer_name": "Nobody Ltd"}, "md")
        self.assertEqual(result["status"], "UNMATCHED")

    def test_missing_customer_input_declines_honestly(self):
        missing = {"resolved": False, "status": "MISSING_INPUT", "reason": "Provide either customer_name or canonical_customer_id."}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=missing):
            result = llm_tools.tool_get_purchase_history({}, "md")
        self.assertEqual(result["status"], "MISSING_INPUT")


class TestPurchaseHistoryRbac(unittest.TestCase):
    def test_only_md_is_allowed(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_purchase_history", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_purchase_history", role), role)

    def test_tool_is_advertised_in_tool_schemas(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        self.assertIn("get_purchase_history", names)


class TestPurchaseHistoryFreshness(unittest.TestCase):
    def test_last_tally_sync_at_reflects_the_real_store_meta(self):
        from agent_core.tally_history.store import TallyHistoricalStore

        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            store.append_records("purchase", [_purchase_record("PV-1", "2026-10-01", 500.0, "cid_abc")["data"]], ["k1"])
            expected_last_run_at = store.get_meta()["last_run_at"]
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=VERIFIED_ABC), \
                 patch("agent_core.tally_history.store.get_tally_historical_store", return_value=store):
                result = llm_tools.tool_get_purchase_history({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["last_tally_sync_at"], expected_last_run_at)
        self.assertIsNotNone(result["last_tally_sync_at"])


# ---------------------------------------------------------------------------
# Part C — control_automation audit logging
# ---------------------------------------------------------------------------
@pytest.fixture
def isolated_automation_env(tmp_path, monkeypatch):
    from agent_core.communication.send_confirmation import SendConfirmationStore
    from agent_core.operations.automation_config import AutomationConfigStore
    from agent_core.operations.kill_switch import AutomationKillSwitch

    cfg_store = AutomationConfigStore(store_dir=tmp_path / "cfg")
    confirm_store = SendConfirmationStore()
    kill_switch = AutomationKillSwitch(state_dir=tmp_path / "ks")
    logged: list[dict] = []

    monkeypatch.setattr("agent_core.operations.automation_config.get_automation_config_store", lambda: cfg_store)
    monkeypatch.setattr("agent_core.communication.send_confirmation.get_send_confirmation_store", lambda: confirm_store)
    monkeypatch.setattr("agent_core.operations.kill_switch.get_kill_switch", lambda: kill_switch)

    def _fake_persist_activity_log(log, *args, **kwargs):
        logged.append(log.to_dict())

    monkeypatch.setattr("agent_core.integrations.activity_logging.persist_activity_log", _fake_persist_activity_log)
    return {"cfg": cfg_store, "confirm": confirm_store, "kill_switch": kill_switch, "logged": logged}


def _propose_and_confirm(job_key: str, action: str, role: str = "md", username: str = "priya"):
    from agent_core.llm.tools import tool_control_automation

    first = tool_control_automation({"action": action, "job_key": job_key}, role, username)
    token = first.get("confirmation_token")
    second = tool_control_automation({"action": action, "job_key": job_key, "confirmation_token": token}, role, username) if token else first
    return first, second


class TestControlAutomationAuditLogging:
    def test_propose_step_alone_creates_zero_audit_entries(self, isolated_automation_env):
        from agent_core.llm.tools import tool_control_automation

        result = tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        assert result["status"] == "CONFIRMATION_REQUIRED"
        assert isolated_automation_env["logged"] == []

    def test_successful_automation_control_creates_exactly_one_audit_entry(self, isolated_automation_env):
        first, second = _propose_and_confirm("snapshot", "disable")
        assert second["status"] == "DONE"
        logged = isolated_automation_env["logged"]
        assert len(logged) == 1
        assert logged[0]["agent_name"] == "control_automation"
        assert logged[0]["trigger"] == "disable"
        assert logged[0]["status"] == "success"

    def test_unauthorized_request_never_logs_a_false_success(self, isolated_automation_env):
        # desk1 is not in APPROVER_ROLES — set_enabled() itself raises
        # UnauthorizedAutomationConfigChangeError once execution is
        # actually attempted.
        first, second = _propose_and_confirm("snapshot", "disable", role="desk1")
        assert second["status"] == "UNAUTHORIZED"
        logged = isolated_automation_env["logged"]
        assert len(logged) == 1
        assert logged[0]["status"] == "failed"
        assert logged[0]["status"] != "success"

    def test_failed_execution_logs_correct_failed_status(self, isolated_automation_env, monkeypatch):
        from agent_core.llm import tools as llm_tools_module

        isolated_automation_env["cfg"].set_enabled("snapshot", True, "md", "priya")

        def _boom(*args, **kwargs):
            raise RuntimeError("simulated failure")

        monkeypatch.setattr(llm_tools_module, "_execute_run_now", _boom)
        first, second = _propose_and_confirm("snapshot", "run_now")
        assert second["status"] == "ERROR"
        logged = isolated_automation_env["logged"]
        assert len(logged) == 1
        assert logged[0]["status"] == "failed"
        assert logged[0]["trigger"] == "run_now"

    def test_blocked_by_kill_switch_logs_as_failed_not_success(self, isolated_automation_env):
        isolated_automation_env["cfg"].set_enabled("snapshot", True, "md", "priya")
        isolated_automation_env["kill_switch"].activate("priya", "md", "testing")
        first, second = _propose_and_confirm("snapshot", "run_now")
        assert second["status"] == "BLOCKED_BY_KILL_SWITCH"
        logged = isolated_automation_env["logged"]
        assert len(logged) == 1
        assert logged[0]["status"] == "failed"

    def test_invalid_or_expired_token_never_logs_anything(self, isolated_automation_env):
        from agent_core.llm.tools import tool_control_automation

        tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")  # propose, discard token
        result = tool_control_automation({"action": "disable", "job_key": "snapshot", "confirmation_token": "garbage"}, "md", "priya")
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert isolated_automation_env["logged"] == []

    def test_chat_and_voice_paths_produce_identical_logging_behavior(self, isolated_automation_env):
        # The function takes no channel parameter at all — chat and voice
        # both call the exact same tool_control_automation(), so this
        # proves there is no hidden channel-specific branch in the
        # logging behavior itself.
        first, second = _propose_and_confirm("tallyIngestion", "disable", username="chat_user")
        assert second["status"] == "DONE"
        assert len(isolated_automation_env["logged"]) == 1

        # second independent action/job pair — a fresh token each time,
        # never reusing the one above — still logs exactly once.
        first2, second2 = _propose_and_confirm("dataIngestion", "disable", username="voice_user")
        assert second2["status"] == "DONE"
        assert len(isolated_automation_env["logged"]) == 2
        assert isolated_automation_env["logged"][1]["input_summary"] == "role=md username=voice_user job_key=dataIngestion"

    def test_no_duplicate_entries_for_a_single_confirmed_action(self, isolated_automation_env):
        first, second = _propose_and_confirm("snapshot", "enable")
        assert second["status"] == "DONE"
        assert len(isolated_automation_env["logged"]) == 1  # not 2

    def test_raw_confirmation_token_is_never_logged(self, isolated_automation_env):
        first, second = _propose_and_confirm("snapshot", "disable")
        token = first["confirmation_token"]
        logged = isolated_automation_env["logged"]
        assert token not in str(logged)

    def test_pre_token_validation_failures_never_log(self, isolated_automation_env):
        from agent_core.llm.tools import tool_control_automation

        tool_control_automation({"action": "delete_everything", "job_key": "snapshot"}, "md", "priya")
        tool_control_automation({"action": "disable", "job_key": "not_a_real_job"}, "md", "priya")
        tool_control_automation({"action": "run_now", "job_key": "dailyReport"}, "md", "priya")
        assert isolated_automation_env["logged"] == []


if __name__ == "__main__":
    unittest.main()
