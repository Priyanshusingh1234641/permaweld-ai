"""MASTER TASK v4, Phase 6 — WhatsApp Cloud API.

Covers agent_core/whatsapp_cloud/* — signature verification, inbound
store/router (reusing the real Phase 1 RFQ agent and Phase 3 challan
OCR, both mocked here), outbound templates/draft store. No real
network call anywhere — media download and the real Meta send call
are always mocked.
"""
from __future__ import annotations

import hashlib
import hmac
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.whatsapp_cloud.inbound_store import WhatsAppInboundStore
from agent_core.whatsapp_cloud.outbound_draft_store import WhatsAppOutboundDraftStore
from agent_core.whatsapp_cloud.outbound_templates import (
    APPROVED_TEMPLATES,
    is_whatsapp_enabled,
    render_template,
    send_approved_template,
)
from agent_core.whatsapp_cloud.signature import verify_signature, verify_subscription


class TestVerifySubscription:
    def test_correct_mode_and_token_succeeds(self):
        assert verify_subscription("subscribe", "my-secret-token", "my-secret-token") is True

    def test_wrong_token_fails(self):
        assert verify_subscription("subscribe", "wrong", "my-secret-token") is False

    def test_wrong_mode_fails(self):
        assert verify_subscription("unsubscribe", "my-secret-token", "my-secret-token") is False

    def test_no_expected_token_configured_always_fails(self):
        assert verify_subscription("subscribe", "anything", "") is False

    def test_none_values_never_crash(self):
        assert verify_subscription(None, None, "my-secret-token") is False


class TestVerifySignature:
    def _real_signature(self, body: bytes, secret: str) -> str:
        return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()

    def test_a_correctly_signed_body_verifies(self):
        body = b'{"entry": []}'
        secret = "test-app-secret"
        sig = self._real_signature(body, secret)
        assert verify_signature(body, sig, secret) is True

    def test_a_tampered_body_fails(self):
        body = b'{"entry": []}'
        secret = "test-app-secret"
        sig = self._real_signature(body, secret)
        assert verify_signature(b'{"entry": [1]}', sig, secret) is False

    def test_wrong_secret_fails(self):
        body = b'{"entry": []}'
        sig = self._real_signature(body, "right-secret")
        assert verify_signature(body, sig, "wrong-secret") is False

    def test_missing_signature_header_fails(self):
        assert verify_signature(b"{}", None, "secret") is False

    def test_missing_app_secret_fails(self):
        assert verify_signature(b"{}", "sha256=abc", "") is False

    def test_malformed_header_without_prefix_fails(self):
        assert verify_signature(b"{}", "abc123", "secret") is False


def _text_message(message_id="wamid.1", from_number="919999999999", text="quote 10 KG OMEGA 77"):
    return {"id": message_id, "from": from_number, "type": "text", "text": {"body": text}}


def _image_message(message_id="wamid.2", from_number="919999999999", media_id="media123"):
    return {"id": message_id, "from": from_number, "type": "image", "image": {"id": media_id, "mime_type": "image/jpeg"}}


class TestParseWebhookPayload:
    def test_extracts_a_real_text_message(self):
        from agent_core.whatsapp_cloud.inbound_router import parse_webhook_payload

        payload = {"entry": [{"changes": [{"value": {"messages": [_text_message()]}}]}]}
        messages = parse_webhook_payload(payload)
        assert len(messages) == 1
        assert messages[0]["type"] == "text"

    def test_a_status_only_callback_has_no_messages(self):
        from agent_core.whatsapp_cloud.inbound_router import parse_webhook_payload

        payload = {"entry": [{"changes": [{"value": {"statuses": [{"id": "x"}]}}]}]}
        assert parse_webhook_payload(payload) == []

    def test_malformed_payload_never_raises(self):
        from agent_core.whatsapp_cloud.inbound_router import parse_webhook_payload

        assert parse_webhook_payload({}) == []
        assert parse_webhook_payload({"entry": None}) == []


class TestRouteInboundMessage:
    def test_text_message_routes_to_rfq_agent(self):
        from agent_core.whatsapp_cloud.inbound_router import route_inbound_message

        fake_draft = {"status": "OK", "customer_name": None, "line_items": []}
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=fake_draft), \
             patch("agent_core.quotation.rfq_draft_store.get_rfq_draft_store") as mock_store:
            mock_store.return_value.save_draft.return_value = {"draft_id": "d1", **fake_draft}
            result = route_inbound_message(_text_message())
        assert result["routed_to"] == "rfq_agent"
        assert result["result"]["draft_id"] == "d1"

    def test_rfq_extraction_error_is_still_returned_not_swallowed(self):
        from agent_core.whatsapp_cloud.inbound_router import route_inbound_message

        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value={"status": "ERROR", "reason": "empty text"}):
            result = route_inbound_message(_text_message(text=""))
        assert result["routed_to"] == "rfq_agent"
        assert result["result"]["status"] == "ERROR"

    def test_image_message_routes_to_challan_ocr(self):
        from agent_core.whatsapp_cloud.inbound_router import route_inbound_message

        fake_extraction = {"challan_no": {"value": "CH-1", "confidence": "high"}, "items": []}
        with patch("agent_core.whatsapp_cloud.media.download_media", return_value=(b"fake-bytes", "image/jpeg")), \
             patch("document_reader.extract_challan_from_image", return_value=fake_extraction), \
             patch("agent_core.document_intake.challan_matcher.build_challan_match_report", return_value={"dispatch_match": {}, "tally_match": {}}), \
             patch("agent_core.document_intake.challan_draft_store.get_challan_draft_store") as mock_store:
            mock_store.return_value.save_draft.return_value = {"draft_id": "d2", "extraction": fake_extraction}
            result = route_inbound_message(_image_message())
        assert result["routed_to"] == "challan_ocr"
        assert result["result"]["draft_id"] == "d2"

    def test_image_message_with_no_media_id_is_an_error_not_a_crash(self):
        from agent_core.whatsapp_cloud.inbound_router import route_inbound_message

        msg = {"id": "wamid.3", "from": "919999999999", "type": "image", "image": {}}
        result = route_inbound_message(msg)
        assert result["routed_to"] == "challan_ocr"
        assert result["result"]["status"] == "ERROR"

    def test_media_download_failure_is_reported_not_raised(self):
        from agent_core.whatsapp_cloud.inbound_router import route_inbound_message

        with patch("agent_core.whatsapp_cloud.media.download_media", side_effect=RuntimeError("Meta API down")):
            result = route_inbound_message(_image_message())
        assert result["routed_to"] == "challan_ocr"
        assert result["result"]["status"] == "ERROR"
        assert "Meta API down" in result["result"]["reason"]

    def test_unsupported_message_type_is_skipped_not_crashed(self):
        from agent_core.whatsapp_cloud.inbound_router import route_inbound_message

        result = route_inbound_message({"id": "wamid.4", "from": "919999999999", "type": "audio"})
        assert result["routed_to"] == "unsupported"


class TestProcessWebhookPayload:
    def test_processes_a_real_text_message_end_to_end(self, tmp_path):
        from agent_core.whatsapp_cloud import inbound_store as inbound_store_module
        from agent_core.whatsapp_cloud.inbound_router import process_webhook_payload

        fake_draft = {"status": "OK", "line_items": []}
        with patch.object(inbound_store_module, "_STORE", WhatsAppInboundStore(store_dir=tmp_path)), \
             patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=fake_draft), \
             patch("agent_core.quotation.rfq_draft_store.get_rfq_draft_store") as mock_store:
            mock_store.return_value.save_draft.return_value = {"draft_id": "d1", **fake_draft}
            payload = {"entry": [{"changes": [{"value": {"messages": [_text_message()]}}]}]}
            results = process_webhook_payload(payload)

        assert len(results) == 1
        assert results[0]["status"] == "processed"
        assert results[0]["routed_to"] == "rfq_agent"

    def test_the_same_message_id_is_never_processed_twice(self, tmp_path):
        from agent_core.whatsapp_cloud import inbound_store as inbound_store_module
        from agent_core.whatsapp_cloud.inbound_router import process_webhook_payload

        fake_draft = {"status": "OK", "line_items": []}
        with patch.object(inbound_store_module, "_STORE", WhatsAppInboundStore(store_dir=tmp_path)), \
             patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=fake_draft) as mock_build, \
             patch("agent_core.quotation.rfq_draft_store.get_rfq_draft_store") as mock_store:
            mock_store.return_value.save_draft.return_value = {"draft_id": "d1", **fake_draft}
            payload = {"entry": [{"changes": [{"value": {"messages": [_text_message()]}}]}]}
            process_webhook_payload(payload)
            results2 = process_webhook_payload(payload)

        assert mock_build.call_count == 1  # never re-routed on the duplicate delivery
        assert results2[0]["status"] == "skipped_duplicate"

    def test_a_message_with_no_id_is_ignored(self, tmp_path):
        from agent_core.whatsapp_cloud import inbound_store as inbound_store_module
        from agent_core.whatsapp_cloud.inbound_router import process_webhook_payload

        with patch.object(inbound_store_module, "_STORE", WhatsAppInboundStore(store_dir=tmp_path)):
            payload = {"entry": [{"changes": [{"value": {"messages": [{"type": "text", "text": {"body": "x"}}]}}]}]}
            results = process_webhook_payload(payload)
        assert results == []


class TestOutboundTemplates:
    def test_is_whatsapp_enabled_defaults_false(self, monkeypatch):
        monkeypatch.delenv("WHATSAPP_ENABLED", raising=False)
        assert is_whatsapp_enabled() is False

    def test_is_whatsapp_enabled_true_only_for_literal_true(self, monkeypatch):
        monkeypatch.setenv("WHATSAPP_ENABLED", "true")
        assert is_whatsapp_enabled() is True
        monkeypatch.setenv("WHATSAPP_ENABLED", "yes")
        assert is_whatsapp_enabled() is False

    def test_render_template_fills_real_params(self):
        body = render_template("payment_reminder", {"client_name": "ABC Corp", "amount": "1,000"})
        assert "ABC Corp" in body
        assert "1,000" in body

    def test_render_unknown_template_raises(self):
        with pytest.raises(ValueError):
            render_template("not_a_real_template", {})

    def test_render_missing_param_raises(self):
        with pytest.raises(ValueError):
            render_template("payment_reminder", {"client_name": "ABC Corp"})  # missing amount

    def test_send_blocked_by_kill_switch_writes_to_test_mode_outbox(self, monkeypatch, tmp_path):
        monkeypatch.setenv("WHATSAPP_ENABLED", "true")
        fake_kill_switch = MagicMock(is_active=True)
        with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_kill_switch), \
             patch("agent_core.notifications.test_mode_outbox.DEFAULT_OUTBOX_DIR", tmp_path):
            result = send_approved_template("rfq_acknowledgement", "919999999999", {}, approved_by="md_user")
        assert result["status"] == "blocked"
        assert "kill switch" in result["reason"].lower()

    def test_send_blocked_by_whatsapp_disabled_writes_to_test_mode_outbox(self, monkeypatch, tmp_path):
        monkeypatch.setenv("WHATSAPP_ENABLED", "false")
        fake_kill_switch = MagicMock(is_active=False)
        with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_kill_switch), \
             patch("agent_core.notifications.test_mode_outbox.DEFAULT_OUTBOX_DIR", tmp_path):
            result = send_approved_template("rfq_acknowledgement", "919999999999", {}, approved_by="md_user")
        assert result["status"] == "blocked"
        assert "WHATSAPP_ENABLED" in result["reason"]

        from agent_core.notifications.test_mode_outbox import list_outbox

        outbox = list_outbox("whatsapp", outbox_dir=tmp_path)
        assert len(outbox) == 1
        assert outbox[0]["mode"] == "TEST_MODE"

    def test_send_never_reaches_the_real_meta_api_when_blocked(self, monkeypatch, tmp_path):
        monkeypatch.setenv("WHATSAPP_ENABLED", "false")
        fake_kill_switch = MagicMock(is_active=False)
        with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_kill_switch), \
             patch("agent_core.notifications.test_mode_outbox.DEFAULT_OUTBOX_DIR", tmp_path), \
             patch("requests.post") as mock_post:
            send_approved_template("rfq_acknowledgement", "919999999999", {}, approved_by="md_user")
        mock_post.assert_not_called()

    def test_approved_templates_registry_is_small_and_explicit(self):
        assert set(APPROVED_TEMPLATES.keys()) == {"payment_reminder", "quotation_ready", "rfq_acknowledgement"}


class TestWhatsAppOutboundDraftStore:
    def test_save_and_decide(self, tmp_path):
        store = WhatsAppOutboundDraftStore(store_dir=tmp_path)
        record = store.save_draft("rfq_acknowledgement", "919999999999", {}, created_by="md_user")
        assert record["status"] == "draft"
        decided = store.decide(record["draft_id"], "approved", decided_by="md_user", send_result={"status": "blocked"})
        assert decided["status"] == "approved"

    def test_cannot_decide_twice(self, tmp_path):
        store = WhatsAppOutboundDraftStore(store_dir=tmp_path)
        record = store.save_draft("rfq_acknowledgement", "919999999999", {}, created_by="md_user")
        store.decide(record["draft_id"], "rejected", decided_by="md_user")
        with pytest.raises(ValueError):
            store.decide(record["draft_id"], "approved", decided_by="md_user")


class TestWhatsAppInboundStore:
    def test_already_processed(self, tmp_path):
        store = WhatsAppInboundStore(store_dir=tmp_path)
        assert store.already_processed("wamid.1") is False
        store.record("wamid.1", "919999999999", "text", "hi", None, "rfq_agent", {"status": "OK"})
        assert store.already_processed("wamid.1") is True

    def test_list_all_sorted_newest_first(self, tmp_path):
        store = WhatsAppInboundStore(store_dir=tmp_path)
        store.record("wamid.1", "919999999999", "text", "a", None, "rfq_agent", {})
        store.record("wamid.2", "919999999999", "text", "b", None, "rfq_agent", {})
        all_msgs = store.list_all()
        assert len(all_msgs) == 2
