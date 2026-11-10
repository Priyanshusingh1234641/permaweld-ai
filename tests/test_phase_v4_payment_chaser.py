"""MASTER TASK v4, Phase 2 — Payment Chaser. Pure agent_core unit tests:
tier determination/template rendering, dispute-flag store, per-party
cooldown store, eligibility gate, and the draft store. No real
customer message is ever sent from this test file — nothing here calls
agent_core.notifications.test_mode_outbox at all.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.collection_intelligence.chaser_cooldown_store import ChaserCooldownStore
from agent_core.collection_intelligence.chaser_eligibility import check_chaser_eligibility, has_recent_receipt
from agent_core.collection_intelligence.dispute_flag_store import DisputeFlagStore
from agent_core.collection_intelligence.payment_chaser import build_payment_chaser_variants, determine_tier
from agent_core.collection_intelligence.payment_chaser_draft_store import PaymentChaserDraftStore


# ---------------------------------------------------------------------------
# Tier determination
# ---------------------------------------------------------------------------


class TestDetermineTier:
    def test_none_overdue_days_is_tier_1(self):
        assert determine_tier(None) == 1

    def test_zero_overdue_days_is_tier_1(self):
        assert determine_tier(0) == 1

    def test_30_days_is_still_tier_1(self):
        assert determine_tier(30) == 1

    def test_31_days_is_tier_2(self):
        assert determine_tier(31) == 2

    def test_60_days_is_still_tier_2(self):
        assert determine_tier(60) == 2

    def test_61_days_is_tier_3(self):
        assert determine_tier(61) == 3

    def test_negative_overdue_days_never_crashes_and_is_tier_1(self):
        assert determine_tier(-5) == 1


# ---------------------------------------------------------------------------
# build_payment_chaser_variants
# ---------------------------------------------------------------------------


class TestBuildPaymentChaserVariants:
    def test_returns_all_four_variants(self):
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 50000.0, overdue_days=10)
        assert set(chaser["variants"].keys()) == {"en_email", "en_whatsapp", "hi_email", "hi_whatsapp"}

    def test_tier_is_derived_from_overdue_days(self):
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 50000.0, overdue_days=90)
        assert chaser["tier"] == 3

    def test_email_variants_have_subject_and_body_whatsapp_variants_have_body_only(self):
        chaser = build_payment_chaser_variants("ABC Corp", "CRITICAL", 100000.0, overdue_days=5)
        assert "subject" in chaser["variants"]["en_email"]
        assert "subject" in chaser["variants"]["hi_email"]
        assert "subject" not in chaser["variants"]["en_whatsapp"]
        assert "subject" not in chaser["variants"]["hi_whatsapp"]

    def test_client_name_appears_in_every_variant_body(self):
        chaser = build_payment_chaser_variants("Zenith Traders", "MEDIUM", 20000.0, overdue_days=5)
        for variant in chaser["variants"].values():
            assert "Zenith Traders" in variant["body"]

    def test_never_fabricates_an_amount_the_real_figure_is_shown(self):
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 123456.0, overdue_days=5)
        # Indian-grouped rendering of 123456.00
        assert "1,23,456" in chaser["variants"]["en_email"]["body"]

    def test_tier_3_language_is_more_urgent_than_tier_1(self):
        tier1 = build_payment_chaser_variants("ABC", "HIGH", 1000.0, overdue_days=5)
        tier3 = build_payment_chaser_variants("ABC", "CRITICAL", 1000.0, overdue_days=90)
        assert "urgent" in tier3["variants"]["en_email"]["body"].lower()
        assert "urgent" not in tier1["variants"]["en_email"]["body"].lower()

    def test_hindi_variants_are_genuinely_different_text_from_english(self):
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 1000.0, overdue_days=5)
        assert chaser["variants"]["en_email"]["body"] != chaser["variants"]["hi_email"]["body"]
        assert chaser["variants"]["en_whatsapp"]["body"] != chaser["variants"]["hi_whatsapp"]["body"]

    def test_no_overdue_days_omits_the_overdue_clause(self):
        chaser = build_payment_chaser_variants("ABC Corp", "LOW", 1000.0, overdue_days=None)
        assert "overdue by" not in chaser["variants"]["en_email"]["body"]

    def test_a_whole_number_float_overdue_days_renders_without_a_decimal(self):
        # Real source data (customer_intelligence.py) carries overdue_days
        # as a float (e.g. 72.0) — live-verification caught this showing
        # as "overdue by 72.0 day(s)" before the fix.
        chaser = build_payment_chaser_variants("Demo Customer 32", "CRITICAL", 3972084.0, overdue_days=72.0)
        assert "overdue by 72 day(s)" in chaser["variants"]["en_email"]["body"]
        assert "72.0" not in chaser["variants"]["en_email"]["body"]


# ---------------------------------------------------------------------------
# DisputeFlagStore
# ---------------------------------------------------------------------------


class TestDisputeFlagStore:
    def test_unflagged_customer_is_not_flagged(self, tmp_path):
        store = DisputeFlagStore(store_dir=tmp_path)
        assert store.is_flagged("abc corp") is False

    def test_set_flag_true_then_is_flagged(self, tmp_path):
        store = DisputeFlagStore(store_dir=tmp_path)
        store.set_flag("abc corp", "ABC Corp", True, "disputed invoice #123", "md_user")
        assert store.is_flagged("abc corp") is True

    def test_clearing_a_flag_works(self, tmp_path):
        store = DisputeFlagStore(store_dir=tmp_path)
        store.set_flag("abc corp", "ABC Corp", True, "disputed", "md_user")
        store.set_flag("abc corp", "ABC Corp", False, "resolved", "md_user")
        assert store.is_flagged("abc corp") is False

    def test_none_customer_key_is_never_flagged(self, tmp_path):
        store = DisputeFlagStore(store_dir=tmp_path)
        assert store.is_flagged(None) is False

    def test_persists_across_instances(self, tmp_path):
        store1 = DisputeFlagStore(store_dir=tmp_path)
        store1.set_flag("abc corp", "ABC Corp", True, "disputed", "md_user")
        store2 = DisputeFlagStore(store_dir=tmp_path)
        assert store2.is_flagged("abc corp") is True

    def test_list_all_returns_real_records(self, tmp_path):
        store = DisputeFlagStore(store_dir=tmp_path)
        store.set_flag("abc corp", "ABC Corp", True, "disputed", "md_user")
        flags = store.list_all()
        assert len(flags) == 1
        assert flags[0]["client_name"] == "ABC Corp"


# ---------------------------------------------------------------------------
# ChaserCooldownStore
# ---------------------------------------------------------------------------


class TestChaserCooldownStore:
    def test_no_record_is_never_in_cooldown(self, tmp_path):
        store = ChaserCooldownStore(store_dir=tmp_path)
        assert store.is_in_cooldown("abc corp", cooldown_days=7) is False

    def test_recently_sent_is_in_cooldown(self, tmp_path):
        store = ChaserCooldownStore(store_dir=tmp_path)
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        store.record_sent("abc corp", when=now)
        assert store.is_in_cooldown("abc corp", cooldown_days=7, now=now + timedelta(days=3)) is True

    def test_cooldown_elapses_after_the_window(self, tmp_path):
        store = ChaserCooldownStore(store_dir=tmp_path)
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        store.record_sent("abc corp", when=now)
        assert store.is_in_cooldown("abc corp", cooldown_days=7, now=now + timedelta(days=8)) is False

    def test_exactly_at_the_boundary_the_cooldown_has_elapsed(self, tmp_path):
        store = ChaserCooldownStore(store_dir=tmp_path)
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        store.record_sent("abc corp", when=now)
        assert store.is_in_cooldown("abc corp", cooldown_days=7, now=now + timedelta(days=7)) is False

    def test_none_customer_key_is_never_in_cooldown(self, tmp_path):
        store = ChaserCooldownStore(store_dir=tmp_path)
        assert store.is_in_cooldown(None, cooldown_days=7) is False


# ---------------------------------------------------------------------------
# chaser_eligibility
# ---------------------------------------------------------------------------


class TestHasRecentReceipt:
    def test_no_receipts_at_all_is_false(self):
        with patch(
            "agent_core.collection_intelligence.receipts_source.get_recorded_receipts",
            return_value={"manual_entries": [], "tally_vouchers": []},
        ):
            assert has_recent_receipt("ABC Corp") is False

    def test_a_recent_manual_entry_counts(self):
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        with patch(
            "agent_core.collection_intelligence.receipts_source.get_recorded_receipts",
            return_value={"manual_entries": [{"date": "2026-11-05"}], "tally_vouchers": []},
        ):
            assert has_recent_receipt("ABC Corp", now=now) is True

    def test_an_old_manual_entry_does_not_count(self):
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        with patch(
            "agent_core.collection_intelligence.receipts_source.get_recorded_receipts",
            return_value={"manual_entries": [{"date": "2026-01-01"}], "tally_vouchers": []},
        ):
            assert has_recent_receipt("ABC Corp", now=now) is False

    def test_a_recent_tally_voucher_counts(self):
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        with patch(
            "agent_core.collection_intelligence.receipts_source.get_recorded_receipts",
            return_value={"manual_entries": [], "tally_vouchers": [{"date": "2026-11-01"}]},
        ):
            assert has_recent_receipt("ABC Corp", now=now) is True


class TestCheckChaserEligibility:
    def test_dispute_flagged_customer_is_never_eligible(self, tmp_path):
        from agent_core.collection_intelligence import chaser_cooldown_store, dispute_flag_store

        with patch.object(dispute_flag_store, "_STORE", dispute_flag_store.DisputeFlagStore(store_dir=tmp_path)), \
             patch.object(chaser_cooldown_store, "_STORE", chaser_cooldown_store.ChaserCooldownStore(store_dir=tmp_path)):
            dispute_flag_store.get_dispute_flag_store().set_flag("abc corp", "ABC Corp", True, "disputed", "md")
            result = check_chaser_eligibility("ABC Corp", "abc corp", cooldown_days=7)
            assert result == {"eligible": False, "reason": "dispute_flagged"}

    def test_recent_receipt_excludes_before_cooldown_is_even_checked(self, tmp_path):
        from agent_core.collection_intelligence import chaser_cooldown_store, dispute_flag_store

        with patch.object(dispute_flag_store, "_STORE", dispute_flag_store.DisputeFlagStore(store_dir=tmp_path)), \
             patch.object(chaser_cooldown_store, "_STORE", chaser_cooldown_store.ChaserCooldownStore(store_dir=tmp_path)), \
             patch(
                 "agent_core.collection_intelligence.receipts_source.get_recorded_receipts",
                 return_value={"manual_entries": [{"date": datetime.now(timezone.utc).date().isoformat()}], "tally_vouchers": []},
             ):
            result = check_chaser_eligibility("ABC Corp", "abc corp", cooldown_days=7)
            assert result == {"eligible": False, "reason": "recent_receipt"}

    def test_in_cooldown_excludes(self, tmp_path):
        from agent_core.collection_intelligence import chaser_cooldown_store, dispute_flag_store

        with patch.object(dispute_flag_store, "_STORE", dispute_flag_store.DisputeFlagStore(store_dir=tmp_path)), \
             patch.object(chaser_cooldown_store, "_STORE", chaser_cooldown_store.ChaserCooldownStore(store_dir=tmp_path)), \
             patch("agent_core.collection_intelligence.receipts_source.get_recorded_receipts", return_value={"manual_entries": [], "tally_vouchers": []}):
            chaser_cooldown_store.get_chaser_cooldown_store().record_sent("abc corp")
            result = check_chaser_eligibility("ABC Corp", "abc corp", cooldown_days=7)
            assert result == {"eligible": False, "reason": "in_cooldown"}

    def test_a_clean_customer_is_eligible(self, tmp_path):
        from agent_core.collection_intelligence import chaser_cooldown_store, dispute_flag_store

        with patch.object(dispute_flag_store, "_STORE", dispute_flag_store.DisputeFlagStore(store_dir=tmp_path)), \
             patch.object(chaser_cooldown_store, "_STORE", chaser_cooldown_store.ChaserCooldownStore(store_dir=tmp_path)), \
             patch("agent_core.collection_intelligence.receipts_source.get_recorded_receipts", return_value={"manual_entries": [], "tally_vouchers": []}):
            result = check_chaser_eligibility("ABC Corp", "abc corp", cooldown_days=7)
            assert result == {"eligible": True, "reason": None}


# ---------------------------------------------------------------------------
# PaymentChaserDraftStore
# ---------------------------------------------------------------------------


class TestPaymentChaserDraftStore:
    def test_save_and_get_round_trips(self, tmp_path):
        store = PaymentChaserDraftStore(store_dir=tmp_path)
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 1000.0, overdue_days=5)
        record = store.save_draft(chaser, "abc corp", created_by="desk3")
        assert store.get(record["draft_id"])["chaser"]["client_name"] == "ABC Corp"
        assert record["status"] == "draft"

    def test_has_open_draft_for_customer(self, tmp_path):
        store = PaymentChaserDraftStore(store_dir=tmp_path)
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 1000.0, overdue_days=5)
        assert store.has_open_draft_for_customer("abc corp") is False
        store.save_draft(chaser, "abc corp", created_by="desk3")
        assert store.has_open_draft_for_customer("abc corp") is True

    def test_decide_approved_sets_fields(self, tmp_path):
        store = PaymentChaserDraftStore(store_dir=tmp_path)
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 1000.0, overdue_days=5)
        record = store.save_draft(chaser, "abc corp", created_by="desk3")
        decided = store.decide(record["draft_id"], "approved", decided_by="md_user", sent_channel="email", sent_language="en", outbox_id="abc123")
        assert decided["status"] == "approved"
        assert decided["sent_channel"] == "email"
        assert decided["outbox_id"] == "abc123"

    def test_cannot_decide_twice(self, tmp_path):
        store = PaymentChaserDraftStore(store_dir=tmp_path)
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 1000.0, overdue_days=5)
        record = store.save_draft(chaser, "abc corp", created_by="desk3")
        store.decide(record["draft_id"], "rejected", decided_by="md_user")
        with pytest.raises(ValueError):
            store.decide(record["draft_id"], "approved", decided_by="md_user")

    def test_decide_missing_draft_raises_keyerror(self, tmp_path):
        store = PaymentChaserDraftStore(store_dir=tmp_path)
        with pytest.raises(KeyError):
            store.decide("nonexistent", "approved", decided_by="md_user")

    def test_list_all_filters_by_status(self, tmp_path):
        store = PaymentChaserDraftStore(store_dir=tmp_path)
        chaser = build_payment_chaser_variants("ABC Corp", "HIGH", 1000.0, overdue_days=5)
        r1 = store.save_draft(chaser, "abc corp", created_by="desk3")
        store.save_draft(chaser, "xyz corp", created_by="desk3")
        store.decide(r1["draft_id"], "approved", decided_by="md_user")
        assert len(store.list_all(status="draft")) == 1
        assert len(store.list_all(status="approved")) == 1
        assert len(store.list_all()) == 2
