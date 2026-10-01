"""Phase 64 — Advanced Business Automation.

Covers the one genuinely new piece of backend state this phase adds:
per-automation enable/disable (agent_core/operations/automation_config.py)
and its two new FastAPI endpoints
(fastapi_service/routers/agent_core_operations.py). Every TS scheduler's
own overlap-guard/run-history/enable-check behavior is covered in
server/tests/services.*Scheduler.test.ts — not duplicated here.

No real email is sent, no real purchase order is created, and no
authoritative business data file is touched anywhere in this file —
every store below is constructed with an explicit tmp_path, never the
real data/ directory.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.operations.automation_config import (
    AutomationConfigStore,
    KNOWN_JOB_KEYS,
    UnauthorizedAutomationConfigChangeError,
    UnknownAutomationJobError,
)


# ---------------------------------------------------------------------------
# AutomationConfigStore
# ---------------------------------------------------------------------------
class TestAutomationConfigStore:
    def test_every_known_job_defaults_to_enabled(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        for key in KNOWN_JOB_KEYS:
            assert store.is_enabled(key) is True

    def test_list_all_includes_every_known_key_even_unconfigured(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        listed = store.list_all()
        assert set(listed.keys()) == set(KNOWN_JOB_KEYS)
        assert all(v["enabled"] is True for v in listed.values())

    def test_only_md_can_change_config(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        with pytest.raises(UnauthorizedAutomationConfigChangeError):
            store.set_enabled("collectionFollowup", False, "desk3", "u")

    def test_unknown_job_key_is_rejected(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        with pytest.raises(UnknownAutomationJobError):
            store.set_enabled("not_a_real_job", False, "md", "boss")

    def test_md_can_disable_and_it_persists(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        store.set_enabled("collectionFollowup", False, "md", "priya")

        reloaded = AutomationConfigStore(store_dir=tmp_path / "cfg")
        assert reloaded.is_enabled("collectionFollowup") is False
        config = reloaded.list_all()["collectionFollowup"]
        assert config["updated_by"] == "priya"
        assert config["updated_at"] is not None

    def test_disabling_one_job_never_affects_another(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        store.set_enabled("collectionFollowup", False, "md", "priya")
        assert store.is_enabled("quotationFollowup") is True
        assert store.is_enabled("snapshot") is True

    def test_re_enabling_restores_true(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        store.set_enabled("snapshot", False, "md", "priya")
        store.set_enabled("snapshot", True, "md", "priya")
        assert store.is_enabled("snapshot") is True

    def test_change_history_is_append_only_and_bounded(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        for i in range(5):
            store.set_enabled("snapshot", i % 2 == 0, "md", "priya")
        history = store.history()
        assert len(history) == 5
        assert history[0]["enabled"] is (4 % 2 == 0)  # most recent change first

    def test_is_enabled_fails_open_on_a_corrupted_store_file(self, tmp_path):
        store_dir = tmp_path / "cfg"
        store_dir.mkdir(parents=True)
        (store_dir / "automation_job_config.json").write_text("{ not valid json", encoding="utf-8")
        store = AutomationConfigStore(store_dir=store_dir)
        # A config-read problem must never silently disable an automation
        # nobody asked to disable.
        assert store.is_enabled("collectionFollowup") is True

    def test_is_enabled_never_raises_even_for_a_totally_unknown_key(self, tmp_path):
        store = AutomationConfigStore(store_dir=tmp_path / "cfg")
        assert store.is_enabled("something_nobody_registered") is True


# ---------------------------------------------------------------------------
# FastAPI endpoints — role gating + correct delegation to the store
# ---------------------------------------------------------------------------
class TestAutomationConfigEndpoints:
    def test_automation_config_list_rejects_non_md(self):
        from fastapi import HTTPException

        from routers.agent_core_operations import RoleOnlyRequest, automation_config

        with pytest.raises(HTTPException) as exc:
            automation_config(RoleOnlyRequest(role="desk1"))
        assert exc.value.status_code == 403

    def test_automation_config_list_returns_the_real_store_contents(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "agent_core.operations.automation_config.get_automation_config_store",
            lambda: AutomationConfigStore(store_dir=tmp_path / "cfg"),
        )
        from routers.agent_core_operations import RoleOnlyRequest, automation_config

        result = automation_config(RoleOnlyRequest(role="md"))
        assert set(result["jobs"].keys()) == set(KNOWN_JOB_KEYS)

    def test_automation_config_set_rejects_non_md(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "agent_core.operations.automation_config.get_automation_config_store",
            lambda: AutomationConfigStore(store_dir=tmp_path / "cfg"),
        )
        from fastapi import HTTPException

        from routers.agent_core_operations import AutomationConfigChangeRequest, automation_config_set

        with pytest.raises(HTTPException) as exc:
            automation_config_set(AutomationConfigChangeRequest(role="desk1", username="u", job_key="collectionFollowup", enabled=False))
        assert exc.value.status_code == 403

    def test_automation_config_set_rejects_an_unknown_job_key_with_400_not_500(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "agent_core.operations.automation_config.get_automation_config_store",
            lambda: AutomationConfigStore(store_dir=tmp_path / "cfg"),
        )
        from fastapi import HTTPException

        from routers.agent_core_operations import AutomationConfigChangeRequest, automation_config_set

        with pytest.raises(HTTPException) as exc:
            automation_config_set(AutomationConfigChangeRequest(role="md", username="priya", job_key="not_a_real_job", enabled=False))
        assert exc.value.status_code == 400

    def test_automation_config_set_by_md_actually_persists_the_change(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "agent_core.operations.automation_config.get_automation_config_store",
            lambda: AutomationConfigStore(store_dir=tmp_path / "cfg"),
        )
        from routers.agent_core_operations import AutomationConfigChangeRequest, RoleOnlyRequest, automation_config, automation_config_set

        result = automation_config_set(AutomationConfigChangeRequest(role="md", username="priya", job_key="collectionFollowup", enabled=False))
        assert result["enabled"] is False
        assert result["job_key"] == "collectionFollowup"

        listed = automation_config(RoleOnlyRequest(role="md"))
        assert listed["jobs"]["collectionFollowup"]["enabled"] is False


# ---------------------------------------------------------------------------
# Claude tools — get_automation_status (read-only) and control_automation
# (the one write-capable tool, confirm-gated). Every store here is an
# isolated tmp_path instance — the real Kill Switch and automation config
# files are never touched, and no underlying job function is ever really
# invoked (each is monkeypatched) — these tests prove CONTROL FLOW
# (confirmation required, token single-use, Kill-Switch/disabled-job
# blocking, unsupported-job honesty), never a real side effect.
# ---------------------------------------------------------------------------
@pytest.fixture
def isolated_automation_stores(tmp_path, monkeypatch):
    from agent_core.communication.send_confirmation import SendConfirmationStore
    from agent_core.operations.kill_switch import AutomationKillSwitch

    cfg_store = AutomationConfigStore(store_dir=tmp_path / "cfg")
    confirm_store = SendConfirmationStore()
    kill_switch = AutomationKillSwitch(state_dir=tmp_path / "ks")

    monkeypatch.setattr("agent_core.operations.automation_config.get_automation_config_store", lambda: cfg_store)
    monkeypatch.setattr("agent_core.communication.send_confirmation.get_send_confirmation_store", lambda: confirm_store)
    monkeypatch.setattr("agent_core.operations.kill_switch.get_kill_switch", lambda: kill_switch)
    return {"cfg": cfg_store, "confirm": confirm_store, "kill_switch": kill_switch}


class TestGetAutomationStatusTool:
    def test_returns_every_known_job_and_run_now_availability(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_get_automation_status

        result = tool_get_automation_status({}, "md")
        assert result["status"] == "OBSERVED"
        assert set(result["jobs"].keys()) == set(KNOWN_JOB_KEYS)
        assert set(result["run_now_available_for"]) == {
            "snapshot", "tallyIngestion", "alertObservation", "dataIngestion", "quotationFollowup", "collectionFollowup",
        }
        assert "kill_switch" in result
        assert result["pending_approvals_count"] == 0
        assert result["pending_approvals"] == []

    def test_reflects_a_real_disabled_job(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_get_automation_status

        isolated_automation_stores["cfg"].set_enabled("snapshot", False, "md", "priya")
        result = tool_get_automation_status({}, "md")
        assert result["jobs"]["snapshot"]["enabled"] is False


class TestControlAutomationTool:
    def test_first_call_never_changes_anything(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        result = tool_control_automation({"action": "disable", "job_key": "collectionFollowup"}, "md")
        assert result["status"] == "CONFIRMATION_REQUIRED"
        assert result["confirmation_token"]
        assert isolated_automation_stores["cfg"].is_enabled("collectionFollowup") is True

    def test_confirmed_disable_persists_and_records_username(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        first = tool_control_automation({"action": "disable", "job_key": "collectionFollowup"}, "md")
        second = tool_control_automation(
            {"action": "disable", "job_key": "collectionFollowup", "confirmation_token": first["confirmation_token"]}, "md", "priya",
        )
        assert second == {"status": "DONE", "action": "disable", "job_key": "collectionFollowup", "enabled": False}
        config = isolated_automation_stores["cfg"].list_all()["collectionFollowup"]
        assert config["enabled"] is False
        assert config["updated_by"] == "priya"

    def test_token_is_single_use(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        first = tool_control_automation({"action": "enable", "job_key": "snapshot"}, "md")
        token = first["confirmation_token"]
        tool_control_automation({"action": "enable", "job_key": "snapshot", "confirmation_token": token}, "md", "priya")
        replay = tool_control_automation({"action": "enable", "job_key": "snapshot", "confirmation_token": token}, "md", "priya")
        assert replay["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"

    def test_missing_or_wrong_token_never_executes(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md")
        result = tool_control_automation({"action": "disable", "job_key": "snapshot", "confirmation_token": "not-a-real-token"}, "md")
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"
        assert isolated_automation_stores["cfg"].is_enabled("snapshot") is True

    def test_token_bound_to_the_exact_action_and_job_key(self, isolated_automation_stores):
        # A token issued for disabling snapshot must not authorize
        # disabling a different job — the confirmation is for one specific
        # stated action, never a generic "yes" blank cheque.
        from agent_core.llm.tools import tool_control_automation

        token = tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md")["confirmation_token"]
        result = tool_control_automation(
            {"action": "disable", "job_key": "tallyIngestion", "confirmation_token": token}, "md",
        )
        assert result["status"] == "CONFIRMATION_EXPIRED_OR_INVALID"

    def test_unknown_job_key_for_enable_disable_is_rejected_before_any_token_is_issued(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        result = tool_control_automation({"action": "disable", "job_key": "not_a_real_job"}, "md")
        assert result["status"] == "UNKNOWN_JOB"
        assert "confirmation_token" not in result

    def test_invalid_action_is_rejected(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        result = tool_control_automation({"action": "delete_everything", "job_key": "snapshot"}, "md")
        assert result["status"] == "INVALID_ACTION"

    def test_run_now_declined_honestly_for_a_job_with_a_real_email_side_effect(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        for excluded_key in ("dailyReport", "core.dailyAlertCheck", "core.eveningSummary", "core.autoStockReport"):
            result = tool_control_automation({"action": "run_now", "job_key": excluded_key}, "md")
            assert result["status"] == "RUN_NOW_NOT_AVAILABLE", excluded_key
            assert "confirmation_token" not in result

    def test_run_now_blocked_when_kill_switch_is_active(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        isolated_automation_stores["kill_switch"].activate("priya", "md", "testing")
        first = tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md")
        result = tool_control_automation(
            {"action": "run_now", "job_key": "snapshot", "confirmation_token": first["confirmation_token"]}, "md",
        )
        assert result["status"] == "BLOCKED_BY_KILL_SWITCH"

    def test_run_now_blocked_when_the_job_itself_is_disabled(self, isolated_automation_stores):
        from agent_core.llm.tools import tool_control_automation

        isolated_automation_stores["cfg"].set_enabled("snapshot", False, "md", "priya")
        first = tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md")
        result = tool_control_automation(
            {"action": "run_now", "job_key": "snapshot", "confirmation_token": first["confirmation_token"]}, "md",
        )
        assert result["status"] == "BLOCKED_DISABLED"

    def test_run_now_dispatches_to_the_real_underlying_python_function(self, isolated_automation_stores, monkeypatch):
        from agent_core.llm import tools as llm_tools

        captured = {}

        def fake_capture(role, snapshot_date, triggered_by):
            captured["called"] = {"role": role, "snapshot_date": snapshot_date, "triggered_by": triggered_by}
            return {"status": "CAPTURED", "fake": True}

        monkeypatch.setattr("agent_core.snapshots.snapshot_capture.capture_daily_snapshot", fake_capture)

        first = llm_tools.tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md")
        result = llm_tools.tool_control_automation(
            {"action": "run_now", "job_key": "snapshot", "confirmation_token": first["confirmation_token"]}, "md", "priya",
        )
        assert result == {"status": "DONE", "action": "run_now", "job_key": "snapshot", "result": {"status": "CAPTURED", "fake": True}}
        assert captured["called"]["triggered_by"] == "voice_control_automation"

    def test_run_now_failure_in_the_underlying_function_is_reported_not_crashed(self, isolated_automation_stores, monkeypatch):
        from agent_core.llm import tools as llm_tools

        def boom(role, snapshot_date, triggered_by):
            raise RuntimeError("disk full")

        monkeypatch.setattr("agent_core.snapshots.snapshot_capture.capture_daily_snapshot", boom)

        first = llm_tools.tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md")
        result = llm_tools.tool_control_automation(
            {"action": "run_now", "job_key": "snapshot", "confirmation_token": first["confirmation_token"]}, "md",
        )
        assert result["status"] == "ERROR"
