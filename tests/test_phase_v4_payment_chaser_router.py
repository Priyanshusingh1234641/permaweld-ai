"""MASTER TASK v4, Phase 2 — the Payment Chaser endpoints added to
fastapi_service/routers/collection_intelligence.py.

Mounts ONLY this router on a fresh FastAPI() app (never
fastapi_service.main.app). Every store is pointed at a tmp_path
directory and get_current_outstanding_intelligence is monkeypatched —
never the real data/collection_intelligence/ or outstanding data.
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

from agent_core.collection_intelligence import chaser_cooldown_store, dispute_flag_store, payment_chaser_draft_store
from agent_core.notifications import test_mode_outbox
from routers import collection_intelligence as collection_intelligence_module


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path):
    with patch.object(dispute_flag_store, "_STORE", dispute_flag_store.DisputeFlagStore(store_dir=tmp_path / "disputes")), \
         patch.object(chaser_cooldown_store, "_STORE", chaser_cooldown_store.ChaserCooldownStore(store_dir=tmp_path / "cooldown")), \
         patch.object(payment_chaser_draft_store, "_STORE", payment_chaser_draft_store.PaymentChaserDraftStore(store_dir=tmp_path / "drafts")), \
         patch.object(test_mode_outbox, "DEFAULT_OUTBOX_DIR", tmp_path / "outbox"):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(collection_intelligence_module.router, prefix="/collection-intelligence")
    return TestClient(app)


def _customer(client="ABC Corp", risk="HIGH", total_outstanding=50000.0, overdue_days=10):
    return {"client": client, "risk": risk, "total_outstanding": total_outstanding, "overdue_days": overdue_days}


def _patch_outstanding(customers):
    return patch(
        "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
        return_value={"customers": customers, "data_authority_note": ""},
    )


class TestGenerateEndpoint:
    def test_generate_creates_a_draft(self, client):
        with _patch_outstanding([_customer()]):
            resp = client.post("/collection-intelligence/payment-chaser/generate", json={"role": "md", "username": "md_user"})
        assert resp.status_code == 200
        assert len(resp.json()["created"]) == 1

    def test_generate_rejects_wrong_role(self, client):
        with _patch_outstanding([_customer()]):
            resp = client.post("/collection-intelligence/payment-chaser/generate", json={"role": "desk1", "username": "someone"})
        assert resp.status_code == 403


class TestListAndGetDraft:
    def test_list_then_get_a_draft(self, client):
        with _patch_outstanding([_customer()]):
            gen = client.post("/collection-intelligence/payment-chaser/generate", json={"role": "md", "username": "md_user"})
        draft_id = gen.json()["created"][0]["draft_id"]

        listed = client.get("/collection-intelligence/payment-chaser/drafts", params={"role": "md"})
        assert listed.status_code == 200
        assert len(listed.json()["drafts"]) == 1

        fetched = client.get(f"/collection-intelligence/payment-chaser/drafts/{draft_id}", params={"role": "md"})
        assert fetched.status_code == 200
        assert fetched.json()["draft_id"] == draft_id

    def test_get_unknown_draft_is_404(self, client):
        resp = client.get("/collection-intelligence/payment-chaser/drafts/nonexistent", params={"role": "md"})
        assert resp.status_code == 404


class TestApproveAndRejectEndpoints:
    def _create_draft(self, client):
        with _patch_outstanding([_customer()]):
            gen = client.post("/collection-intelligence/payment-chaser/generate", json={"role": "md", "username": "md_user"})
        return gen.json()["created"][0]["draft_id"]

    def test_approve_queues_to_outbox(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(
            f"/collection-intelligence/payment-chaser/drafts/{draft_id}/approve",
            json={"role": "md", "username": "md_user", "channel": "whatsapp", "language": "hi"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"
        outbox = test_mode_outbox.list_outbox("whatsapp")
        assert len(outbox) == 1

    def test_approve_rejects_non_md(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(
            f"/collection-intelligence/payment-chaser/drafts/{draft_id}/approve",
            json={"role": "desk3", "username": "desk3_user", "channel": "email", "language": "en"},
        )
        assert resp.status_code == 403

    def test_approve_twice_is_409(self, client):
        draft_id = self._create_draft(client)
        client.post(
            f"/collection-intelligence/payment-chaser/drafts/{draft_id}/approve",
            json={"role": "md", "username": "md_user", "channel": "email", "language": "en"},
        )
        resp = client.post(
            f"/collection-intelligence/payment-chaser/drafts/{draft_id}/approve",
            json={"role": "md", "username": "md_user", "channel": "email", "language": "en"},
        )
        assert resp.status_code == 409

    def test_reject_works(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(
            f"/collection-intelligence/payment-chaser/drafts/{draft_id}/reject",
            json={"role": "md", "username": "md_user"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"


class TestDisputeFlagEndpoints:
    def test_md_can_set_a_flag(self, client):
        resp = client.post(
            "/collection-intelligence/payment-chaser/dispute-flag",
            json={"role": "md", "username": "md_user", "client_name": "ABC Corp", "flagged": True, "reason": "disputed invoice"},
        )
        assert resp.status_code == 200
        listed = client.get("/collection-intelligence/payment-chaser/dispute-flags", params={"role": "desk3"})
        assert len(listed.json()["flags"]) == 1

    def test_non_md_cannot_set_a_flag(self, client):
        resp = client.post(
            "/collection-intelligence/payment-chaser/dispute-flag",
            json={"role": "desk3", "username": "desk3_user", "client_name": "ABC Corp", "flagged": True, "reason": "disputed"},
        )
        assert resp.status_code == 403
