"""fastapi_service/routers/notifications.py's /send-email vs the
dedicated /send-login-code route — owner request, 2026-12-04, OTP Stage
2 prep. Mounts ONLY this router on a fresh FastAPI() app (same
convention as tests/test_tally_connect_background_sync_routes.py).

The whole point, proven end-to-end here: a login code sent through
/send-login-code reaches an address covered only by
LOGIN_CODE_ALLOWED_RECIPIENTS, while the exact same address through the
general /send-email route (every other sender's path) is blocked.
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

from routers import notifications as notifications_module


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(notifications_module.router)
    return TestClient(app)


ENV = {
    "LIVE_SEND_ENABLED": "true",
    "LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com",
    "LOGIN_CODE_ALLOWED_RECIPIENTS": "lijo@permaweld.com",
}


class TestSendLoginCodeRoute:
    def test_a_login_code_only_address_is_sent_through_send_login_code(self, client):
        with patch.dict("os.environ", ENV), \
             patch("report_sender.send_email_with_pdf") as mock_send:
            mock_send.return_value = {"success": True, "message": "Email sent to lijo@permaweld.com"}
            resp = client.post("/send-login-code", json={
                "to_email": "lijo@permaweld.com",
                "subject": "Your Permaweld AI login code",
                "body_text": "Your Permaweld AI login code is 123456. Valid for 10 minutes. If this wasn't you, contact Priyanshu.",
                "from_name": "Permaweld Security",
            })
        assert resp.status_code == 200
        assert resp.json()["success"] is True
        # The route hardcodes allow_login_code_recipients=True — never a
        # caller-supplied field.
        _, kwargs = mock_send.call_args
        assert kwargs.get("allow_login_code_recipients") is True

    def test_the_same_address_through_the_general_send_email_route_is_blocked(self, client):
        """This is the real, non-mocked integration proof: the general
        route never passes allow_login_code_recipients, so report_sender's
        own real allowlist check blocks an address that's only on
        LOGIN_CODE_ALLOWED_RECIPIENTS, not on LIVE_SEND_ALLOWED_RECIPIENTS."""
        with patch.dict("os.environ", ENV):
            resp = client.post("/send-email", json={
                "to_emails": ["lijo@permaweld.com"],
                "subject": "Daily Report",
                "body_text": "b",
            })
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is False
        assert "not in allowlist" in body["message"]

    def test_an_address_covered_by_the_general_allowlist_still_works_through_send_login_code(self, client):
        with patch.dict("os.environ", ENV), \
             patch("report_sender.send_email_with_pdf") as mock_send:
            mock_send.return_value = {"success": True, "message": "Email sent to priyanshu@permaweld.com"}
            resp = client.post("/send-login-code", json={
                "to_email": "priyanshu@permaweld.com",
                "subject": "Your Permaweld AI login code",
                "body_text": "code body",
            })
        assert resp.status_code == 200
        assert resp.json()["success"] is True
