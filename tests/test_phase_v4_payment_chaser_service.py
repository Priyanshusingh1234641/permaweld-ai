"""MASTER TASK v4, Phase 2 — fastapi_service/services/payment_chaser_service.py.

Every store is pointed at a tmp_path directory; get_current_outstanding_
intelligence is monkeypatched to a small, fully-controlled fixture — no
real data/collection_intelligence/ or outstanding data is ever touched.
send_test_mode is exercised for real but against a tmp outbox dir, never
the real data/_test_outbox/ — and never any real email/WhatsApp sender
(that module has no code path to one at all).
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

from agent_core.collection_intelligence import chaser_cooldown_store, dispute_flag_store, payment_chaser_draft_store
from agent_core.notifications import test_mode_outbox


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path):
    with patch.object(dispute_flag_store, "_STORE", dispute_flag_store.DisputeFlagStore(store_dir=tmp_path / "disputes")), \
         patch.object(chaser_cooldown_store, "_STORE", chaser_cooldown_store.ChaserCooldownStore(store_dir=tmp_path / "cooldown")), \
         patch.object(payment_chaser_draft_store, "_STORE", payment_chaser_draft_store.PaymentChaserDraftStore(store_dir=tmp_path / "drafts")), \
         patch.object(test_mode_outbox, "DEFAULT_OUTBOX_DIR", tmp_path / "outbox"):
        yield


def _customer(client="ABC Corp", risk="HIGH", total_outstanding=50000.0, overdue_days=10):
    return {"client": client, "risk": risk, "total_outstanding": total_outstanding, "overdue_days": overdue_days}


def _patch_outstanding(customers):
    return patch(
        "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
        return_value={"customers": customers, "data_authority_note": ""},
    )


class TestGenerateDrafts:
    def test_wrong_role_is_rejected(self):
        from services.payment_chaser_service import generate_drafts

        with pytest.raises(PermissionError):
            generate_drafts("desk1", "someone")

    def test_a_clean_high_risk_customer_gets_a_draft(self):
        from services.payment_chaser_service import generate_drafts

        with _patch_outstanding([_customer()]):
            result = generate_drafts("md", "md_user")
        assert len(result["created"]) == 1
        assert result["created"][0]["chaser"]["client_name"] == "ABC Corp"
        assert result["skipped"] == []

    def test_below_min_risk_customer_is_skipped_entirely_not_in_either_list(self):
        from services.payment_chaser_service import generate_drafts

        with _patch_outstanding([_customer(risk="LOW")]):
            result = generate_drafts("md", "md_user", min_risk="HIGH")
        assert result["created"] == []
        assert result["skipped"] == []

    def test_dispute_flagged_customer_is_skipped_with_reason(self):
        from services.payment_chaser_service import generate_drafts

        dispute_flag_store.get_dispute_flag_store().set_flag("abc corp", "ABC Corp", True, "disputed", "md_user")
        with _patch_outstanding([_customer()]):
            result = generate_drafts("md", "md_user")
        assert result["created"] == []
        assert result["skipped"] == [{"client_name": "ABC Corp", "reason": "dispute_flagged"}]

    def test_customer_in_cooldown_is_skipped_with_reason(self):
        from services.payment_chaser_service import generate_drafts

        chaser_cooldown_store.get_chaser_cooldown_store().record_sent("abc corp")
        with _patch_outstanding([_customer()]):
            result = generate_drafts("md", "md_user")
        assert result["created"] == []
        assert result["skipped"] == [{"client_name": "ABC Corp", "reason": "in_cooldown"}]

    def test_customer_with_recent_receipt_is_skipped(self):
        from services.payment_chaser_service import generate_drafts

        from datetime import datetime, timezone

        with _patch_outstanding([_customer()]), patch(
            "agent_core.collection_intelligence.receipts_source.get_recorded_receipts",
            return_value={"manual_entries": [{"date": datetime.now(timezone.utc).date().isoformat()}], "tally_vouchers": []},
        ):
            result = generate_drafts("md", "md_user")
        assert result["created"] == []
        assert result["skipped"] == [{"client_name": "ABC Corp", "reason": "recent_receipt"}]

    def test_a_second_generate_call_does_not_duplicate_a_pending_draft(self):
        from services.payment_chaser_service import generate_drafts

        with _patch_outstanding([_customer()]):
            first = generate_drafts("md", "md_user")
            second = generate_drafts("md", "md_user")
        assert len(first["created"]) == 1
        assert second["created"] == []
        assert second["skipped"] == [{"client_name": "ABC Corp", "reason": "draft_already_pending"}]


class TestApproveDraft:
    def _make_draft(self):
        from services.payment_chaser_service import generate_drafts

        with _patch_outstanding([_customer()]):
            result = generate_drafts("md", "md_user")
        return result["created"][0]["draft_id"]

    def test_non_md_cannot_approve(self):
        from services.payment_chaser_service import approve_draft

        draft_id = self._make_draft()
        with pytest.raises(PermissionError):
            approve_draft(draft_id, "desk3", "desk3_user", "email", "en")

    def test_md_approve_writes_to_test_mode_outbox_and_records_cooldown(self):
        from services.payment_chaser_service import approve_draft

        draft_id = self._make_draft()
        decided = approve_draft(draft_id, "md", "md_user", "email", "en")
        assert decided["status"] == "approved"
        assert decided["outbox_id"] is not None

        outbox_records = test_mode_outbox.list_outbox("email")
        assert len(outbox_records) == 1
        assert outbox_records[0]["to"] == ["ABC Corp"]
        assert outbox_records[0]["mode"] == "TEST_MODE"

        assert chaser_cooldown_store.get_chaser_cooldown_store().get_last_sent("abc corp") is not None

    def test_invalid_channel_rejected(self):
        from services.payment_chaser_service import approve_draft

        draft_id = self._make_draft()
        with pytest.raises(ValueError):
            approve_draft(draft_id, "md", "md_user", "sms", "en")

    def test_invalid_language_rejected(self):
        from services.payment_chaser_service import approve_draft

        draft_id = self._make_draft()
        with pytest.raises(ValueError):
            approve_draft(draft_id, "md", "md_user", "email", "fr")

    def test_cannot_approve_twice(self):
        from services.payment_chaser_service import approve_draft

        draft_id = self._make_draft()
        approve_draft(draft_id, "md", "md_user", "email", "en")
        with pytest.raises(ValueError):
            approve_draft(draft_id, "md", "md_user", "email", "en")

    def test_missing_draft_raises_keyerror(self):
        from services.payment_chaser_service import approve_draft

        with pytest.raises(KeyError):
            approve_draft("nonexistent", "md", "md_user", "email", "en")


class TestRejectDraft:
    def test_non_md_cannot_reject(self):
        from services.payment_chaser_service import generate_drafts, reject_draft

        with _patch_outstanding([_customer()]):
            draft_id = generate_drafts("md", "md_user")["created"][0]["draft_id"]
        with pytest.raises(PermissionError):
            reject_draft(draft_id, "desk3", "desk3_user")

    def test_md_reject_works(self):
        from services.payment_chaser_service import generate_drafts, reject_draft

        with _patch_outstanding([_customer()]):
            draft_id = generate_drafts("md", "md_user")["created"][0]["draft_id"]
        decided = reject_draft(draft_id, "md", "md_user")
        assert decided["status"] == "rejected"


class TestDisputeFlags:
    def test_non_md_cannot_set_a_flag(self):
        from services.payment_chaser_service import set_dispute_flag

        with pytest.raises(PermissionError):
            set_dispute_flag("desk3", "desk3_user", "ABC Corp", True, "disputed")

    def test_md_can_set_and_list_a_flag(self):
        from services.payment_chaser_service import list_dispute_flags, set_dispute_flag

        set_dispute_flag("md", "md_user", "ABC Corp", True, "disputed invoice")
        flags = list_dispute_flags("desk3")["flags"]
        assert len(flags) == 1
        assert flags[0]["client_name"] == "ABC Corp"
        assert flags[0]["flagged"] is True

    def test_dispute_flagged_customer_is_excluded_from_generation_end_to_end(self):
        from services.payment_chaser_service import generate_drafts, set_dispute_flag

        set_dispute_flag("md", "md_user", "ABC Corp", True, "disputed invoice")
        with _patch_outstanding([_customer()]):
            result = generate_drafts("md", "md_user")
        assert result["created"] == []
