"""MASTER TASK v4, Phase 6 — fastapi_service/routers/whatsapp_cloud.py.

Mounts ONLY this router on a fresh FastAPI() app. No real network call
anywhere.
"""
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

from agent_core.whatsapp_cloud import inbound_store, outbound_draft_store
from routers import whatsapp_cloud as whatsapp_cloud_module


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path, monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
    monkeypatch.delenv("WHATSAPP_ENABLED", raising=False)
    with patch.object(inbound_store, "_STORE", inbound_store.WhatsAppInboundStore(store_dir=tmp_path / "inbound")), \
         patch.object(outbound_draft_store, "_STORE", outbound_draft_store.WhatsAppOutboundDraftStore(store_dir=tmp_path / "outbound")):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(whatsapp_cloud_module.router, prefix="/whatsapp-cloud")
    return TestClient(app)


class TestWebhookVerifyEndpoint:
    def test_correct_token_echoes_the_challenge(self, client):
        resp = client.get("/whatsapp-cloud/webhook/verify", params={"mode": "subscribe", "token": "test-verify-token", "challenge": "12345"})
        assert resp.status_code == 200
        assert resp.text == "12345"

    def test_wrong_token_is_403(self, client):
        resp = client.get("/whatsapp-cloud/webhook/verify", params={"mode": "subscribe", "token": "wrong", "challenge": "12345"})
        assert resp.status_code == 403


class TestWebhookEndpoint:
    def test_processes_a_payload_with_no_messages_cleanly(self, client):
        resp = client.post("/whatsapp-cloud/webhook", json={"entry": []})
        assert resp.status_code == 200
        assert resp.json()["results"] == []

    def test_processes_a_real_text_message(self, client):
        fake_draft = {"status": "OK", "line_items": []}
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=fake_draft), \
             patch("agent_core.quotation.rfq_draft_store.get_rfq_draft_store") as mock_store:
            mock_store.return_value.save_draft.return_value = {"draft_id": "d1", **fake_draft}
            resp = client.post(
                "/whatsapp-cloud/webhook",
                json={"entry": [{"changes": [{"value": {"messages": [{"id": "wamid.1", "from": "919999999999", "type": "text", "text": {"body": "quote"}}]}}]}]},
            )
        assert resp.status_code == 200
        assert resp.json()["results"][0]["routed_to"] == "rfq_agent"


class TestStatusEndpoint:
    def test_md_can_view_status(self, client):
        resp = client.get("/whatsapp-cloud/status", params={"role": "md"})
        assert resp.status_code == 200
        assert resp.json()["whatsapp_enabled"] is False

    def test_non_md_is_rejected(self, client):
        resp = client.get("/whatsapp-cloud/status", params={"role": "desk1"})
        assert resp.status_code == 403


class TestOutboundDraftEndpoints:
    def test_md_can_queue_and_list_a_draft(self, client):
        resp = client.post(
            "/whatsapp-cloud/outbound/queue",
            json={"role": "md", "username": "md_user", "template_name": "rfq_acknowledgement", "to_number": "919999999999", "params": {}},
        )
        assert resp.status_code == 200
        drafts = client.get("/whatsapp-cloud/outbound/drafts", params={"role": "md"}).json()["drafts"]
        assert len(drafts) == 1

    def test_queue_with_unknown_template_is_400(self, client):
        resp = client.post(
            "/whatsapp-cloud/outbound/queue",
            json={"role": "md", "username": "md_user", "template_name": "not_real", "to_number": "919999999999", "params": {}},
        )
        assert resp.status_code == 400

    def test_approve_a_draft_records_a_blocked_send(self, client):
        queued = client.post(
            "/whatsapp-cloud/outbound/queue",
            json={"role": "md", "username": "md_user", "template_name": "rfq_acknowledgement", "to_number": "919999999999", "params": {}},
        ).json()
        resp = client.post(f"/whatsapp-cloud/outbound/drafts/{queued['draft_id']}/approve", json={"role": "md", "username": "md_user"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"
        assert resp.json()["send_result"]["status"] == "blocked"

    def test_reject_a_draft(self, client):
        queued = client.post(
            "/whatsapp-cloud/outbound/queue",
            json={"role": "md", "username": "md_user", "template_name": "rfq_acknowledgement", "to_number": "919999999999", "params": {}},
        ).json()
        resp = client.post(f"/whatsapp-cloud/outbound/drafts/{queued['draft_id']}/reject", json={"role": "md", "username": "md_user"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    def test_non_md_cannot_queue(self, client):
        resp = client.post(
            "/whatsapp-cloud/outbound/queue",
            json={"role": "desk1", "username": "u", "template_name": "rfq_acknowledgement", "to_number": "919999999999", "params": {}},
        )
        assert resp.status_code == 403
