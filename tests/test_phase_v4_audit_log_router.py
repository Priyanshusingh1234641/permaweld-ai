"""MASTER TASK v4, Phase 7 — fastapi_service/routers/audit_log.py."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI
from fastapi.testclient import TestClient

import agent_core.integrations.audit_log as audit_log_module
from routers import audit_log as audit_log_router_module


@pytest.fixture(autouse=True)
def _isolated_log(tmp_path):
    with patch.object(audit_log_module, "_LOG", audit_log_module.AuditLog(log_dir=tmp_path)):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(audit_log_router_module.router, prefix="/audit-log")
    return TestClient(app)


class TestListEntries:
    def test_md_can_list_entries(self, client):
        audit_log_module.get_audit_log().append("md_user", "rfq.approved", {"item_id": "d1"})
        resp = client.get("/audit-log/entries", params={"role": "md"})
        assert resp.status_code == 200
        assert resp.json()["total_entries"] == 1

    def test_non_md_is_rejected(self, client):
        resp = client.get("/audit-log/entries", params={"role": "desk1"})
        assert resp.status_code == 403

    def test_pagination(self, client):
        for i in range(5):
            audit_log_module.get_audit_log().append("md_user", "rfq.approved", {"item_id": f"d{i}"})
        resp = client.get("/audit-log/entries", params={"role": "md", "limit": 2, "offset": 1})
        assert len(resp.json()["entries"]) == 2
        assert resp.json()["total_entries"] == 5


class TestVerify:
    def test_md_can_verify_a_clean_chain(self, client):
        audit_log_module.get_audit_log().append("md_user", "rfq.approved", {"item_id": "d1"})
        resp = client.get("/audit-log/verify", params={"role": "md"})
        assert resp.status_code == 200
        assert resp.json()["valid"] is True

    def test_non_md_is_rejected(self, client):
        resp = client.get("/audit-log/verify", params={"role": "desk1"})
        assert resp.status_code == 403


class TestRecordEntry:
    """New endpoint — the one write entry point for a caller outside this
    Python process (server/src/routes/admin.routes.ts's user-management
    actions; every Phase 1-6 draft store and the ApprovalEngine still call
    record_decision() directly in-process, unchanged)."""

    def test_md_can_record_a_real_entry(self, client):
        resp = client.post(
            "/audit-log/record",
            params={"role": "md"},
            json={"actor": "md1", "action": "user.password_reset", "details": {"target_username": "desk4"}},
        )
        assert resp.status_code == 200
        entries = audit_log_module.get_audit_log().list_all()
        assert len(entries) == 1
        assert entries[0]["actor"] == "md1"
        assert entries[0]["action"] == "user.password_reset"
        assert entries[0]["details"] == {"target_username": "desk4"}

    def test_defaults_details_to_an_empty_dict_when_omitted(self, client):
        resp = client.post("/audit-log/record", params={"role": "md"}, json={"actor": "md1", "action": "user.deleted"})
        assert resp.status_code == 200
        assert audit_log_module.get_audit_log().list_all()[0]["details"] == {}

    def test_non_md_is_rejected_and_nothing_is_written(self, client):
        resp = client.post(
            "/audit-log/record",
            params={"role": "desk1"},
            json={"actor": "desk1", "action": "user.password_reset", "details": {}},
        )
        assert resp.status_code == 403
        assert audit_log_module.get_audit_log().list_all() == []

    def test_appends_to_the_same_hash_chain_a_normal_in_process_record_decision_call_uses(self, client):
        audit_log_module.get_audit_log().append("rfq_agent", "rfq.approved", {"item_id": "d1"})
        resp = client.post(
            "/audit-log/record",
            params={"role": "md"},
            json={"actor": "md1", "action": "user.password_reset", "details": {"target_username": "desk4"}},
        )
        assert resp.status_code == 200
        result = audit_log_module.get_audit_log().verify_chain()
        assert result["valid"] is True
        assert len(audit_log_module.get_audit_log().list_all()) == 2
