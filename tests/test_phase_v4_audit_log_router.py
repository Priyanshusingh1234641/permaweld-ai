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
