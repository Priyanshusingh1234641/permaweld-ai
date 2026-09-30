"""Phase 58 — Customer Follow-up & Quotation-to-Order Automation.

All tests use isolated tmp directories/fixtures and a monkeypatched
QUOTE_LOG_PATH — never the real production quote_log.json, never the real
data/quotation_followup/ store, never the real
data/cross_desk_notifications.json. No real customer message (email/
WhatsApp) is ever sent — this phase's automated path only ever produces
internal notifications/tasks, and no code anywhere in this test file
calls an email/WhatsApp sender.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.quotation_followup import quotation_source  # noqa: E402
from agent_core.quotation_followup.conversion_service import (  # noqa: E402
    AlreadyConvertedError,
    ConversionNotAllowedError,
    QuotationNotFoundError,
    convert_quotation_to_order,
)
from agent_core.quotation_followup.followup_config_store import FollowUpConfig, FollowUpConfigStore, UnauthorizedFollowUpConfigChangeError  # noqa: E402
from agent_core.quotation_followup.followup_engine import build_followup_dashboard, sweep_expire_stale_quotations  # noqa: E402
from agent_core.quotation_followup.followup_task_store import (  # noqa: E402
    CANCELLED,
    COMPLETED,
    FollowUpTaskStore,
    InvalidTaskStateError,
    PENDING as TASK_PENDING,
    UnauthorizedTaskChangeError,
)
from agent_core.quotation_followup.internal_notifications import _DedupStore, push_internal_notification  # noqa: E402
from agent_core.quotation_followup.quotation_status_store import (  # noqa: E402
    ACCEPTED,
    CONVERTED,
    EXPIRED,
    PENDING,
    REJECTED,
    QuotationStatusStore,
    UnauthorizedFollowUpChangeError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _write_quote_log(path: Path, quotations: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(quotations, f)


def _q(quote_no, client, qdate, created_at=None, grand_total=10000):
    return {
        "quote_no": quote_no, "client_name": client, "client": client, "date": qdate,
        "grand_total": grand_total, "category": "Product", "created_at": created_at or f"{qdate} 10:00",
    }


@pytest.fixture()
def quote_log(tmp_path, monkeypatch):
    path = tmp_path / "quote_log.json"
    monkeypatch.setattr(quotation_source, "QUOTE_LOG_PATH", path)
    return path


@pytest.fixture()
def status_store(tmp_path):
    return QuotationStatusStore(store_dir=tmp_path / "status")


@pytest.fixture()
def task_store(tmp_path):
    return FollowUpTaskStore(store_dir=tmp_path / "tasks")


@pytest.fixture()
def config_store(tmp_path):
    return FollowUpConfigStore(store_dir=tmp_path / "config")


@pytest.fixture()
def cdn_file(tmp_path, monkeypatch):
    import agent_core.quotation_followup.internal_notifications as notif_mod

    path = tmp_path / "cross_desk_notifications.json"
    monkeypatch.setattr(notif_mod, "CDN_PATH", path)
    return path


@pytest.fixture()
def dedup_store(tmp_path):
    return _DedupStore(store_dir=tmp_path / "dedup")


TODAY = date(2026, 9, 30)


# ---------------------------------------------------------------------------
# A. Quotation status handling
# ---------------------------------------------------------------------------


class TestQuotationStatusHandling:
    def test_a_freshly_logged_quotation_has_no_stored_status_and_defaults_to_pending_in_the_dashboard(self, quote_log, status_store, task_store, config_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", TODAY.isoformat())])
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["by_quote_no"]["Q-1/09"]["status"] == PENDING
        assert dash["by_quote_no"]["Q-1/09"]["stored_status"] is None

    def test_setting_a_real_status_is_reflected_in_the_dashboard(self, quote_log, status_store, task_store, config_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", TODAY.isoformat())])
        status_store.set_status("Q-1/09", ACCEPTED, "md1", "md")
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["by_quote_no"]["Q-1/09"]["status"] == ACCEPTED
        assert len(dash["accepted_awaiting_conversion"]) == 1

    def test_non_allowed_role_cannot_set_status(self, status_store):
        with pytest.raises(UnauthorizedFollowUpChangeError):
            status_store.set_status("Q-1/09", ACCEPTED, "desk4_user", "desk4")

    def test_converted_is_not_settable_via_the_plain_status_path(self, status_store):
        from agent_core.quotation_followup.quotation_status_store import InvalidQuotationStatusError

        with pytest.raises(InvalidQuotationStatusError):
            status_store.set_status("Q-1/09", CONVERTED, "md1", "md")

    def test_status_changes_are_fully_audited_never_silently(self, status_store):
        status_store.set_status("Q-1/09", ACCEPTED, "md1", "md", notes="verbal confirmation")
        status_store.set_status("Q-1/09", REJECTED, "md1", "md", notes="changed mind")
        rec = status_store.get("Q-1/09")
        assert len(rec.history) == 2
        assert rec.history[0]["status"] == ACCEPTED
        assert rec.history[1]["status"] == REJECTED
        assert rec.history[1]["previous_status"] == ACCEPTED


# ---------------------------------------------------------------------------
# B. Expiry detection using the configured timezone / validity window
# ---------------------------------------------------------------------------


class TestExpiryDetection:
    def test_a_quotation_past_the_default_validity_window_is_expired(self, quote_log, status_store, task_store, config_store):
        old_date = (TODAY - timedelta(days=40)).isoformat()
        _write_quote_log(quote_log, [_q("Q-OLD/09", "Acme Ltd", old_date)])
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["by_quote_no"]["Q-OLD/09"]["status"] == EXPIRED
        assert len(dash["expired_unresolved"]) == 1

    def test_a_recent_quotation_is_not_expired(self, quote_log, status_store, task_store, config_store):
        recent_date = (TODAY - timedelta(days=5)).isoformat()
        _write_quote_log(quote_log, [_q("Q-NEW/09", "Acme Ltd", recent_date)])
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["by_quote_no"]["Q-NEW/09"]["status"] == PENDING

    def test_nearing_expiry_uses_the_configured_warning_window(self, quote_log, status_store, task_store, config_store):
        # validity = date + 30 days; today is 25 days after quote_date -> 5 days left
        qdate = (TODAY - timedelta(days=25)).isoformat()
        _write_quote_log(quote_log, [_q("Q-SOON/09", "Acme Ltd", qdate)])
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert len(dash["nearing_expiry"]) == 1
        assert dash["nearing_expiry"][0]["days_to_expiry"] == 5

    def test_the_expiry_sweep_marks_stale_pending_quotations_expired_and_is_idempotent(self, quote_log, status_store, config_store):
        old_date = (TODAY - timedelta(days=40)).isoformat()
        _write_quote_log(quote_log, [_q("Q-OLD/09", "Acme Ltd", old_date)])
        first = sweep_expire_stale_quotations(config_store.get(), TODAY, status_store)
        assert first == ["Q-OLD/09"]
        assert status_store.get("Q-OLD/09").status == EXPIRED
        first_history_len = len(status_store.get("Q-OLD/09").history)

        second = sweep_expire_stale_quotations(config_store.get(), TODAY, status_store)
        assert second == []  # already expired — a real no-op, not re-processed
        assert len(status_store.get("Q-OLD/09").history) == first_history_len

    def test_the_sweep_never_overwrites_a_real_human_decision(self, quote_log, status_store, config_store):
        old_date = (TODAY - timedelta(days=40)).isoformat()
        _write_quote_log(quote_log, [_q("Q-OLD/09", "Acme Ltd", old_date)])
        status_store.set_status("Q-OLD/09", ACCEPTED, "md1", "md")
        sweep_expire_stale_quotations(config_store.get(), TODAY, status_store)
        assert status_store.get("Q-OLD/09").status == ACCEPTED  # never silently overwritten to EXPIRED

    def test_validity_window_is_configurable(self, quote_log, status_store, task_store, config_store):
        config_store.update("md", "md1", default_validity_days=10)
        qdate = (TODAY - timedelta(days=15)).isoformat()
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", qdate)])
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["by_quote_no"]["Q-1/09"]["status"] == EXPIRED  # 15 days > the now-configured 10-day validity


# ---------------------------------------------------------------------------
# C. Follow-up task creation and assignment
# ---------------------------------------------------------------------------


class TestTaskCreationAndAssignment:
    def test_a_real_task_can_be_created_and_assigned(self, task_store):
        task = task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key="acme ltd",
            assigned_to="desk1_user", due_date="2026-10-05", priority="HIGH",
            reason="No response after 5 days", notes="", requires_external_contact=False,
            username="md1", role="md",
        )
        assert task.status == TASK_PENDING
        assert task.assigned_to == "desk1_user"
        assert len(task.history) == 1

    def test_task_creation_requires_an_allowed_role(self, task_store):
        with pytest.raises(UnauthorizedTaskChangeError):
            task_store.create_task(
                quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="x",
                due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
                requires_external_contact=False, username="desk4_user", role="desk4",
            )

    def test_a_blank_customer_name_is_rejected(self, task_store):
        with pytest.raises(ValueError):
            task_store.create_task(
                quote_no=None, customer_name="   ", customer_key=None, assigned_to="x",
                due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
                requires_external_contact=False, username="md1", role="md",
            )

    def test_an_invalid_priority_is_rejected(self, task_store):
        with pytest.raises(InvalidTaskStateError):
            task_store.create_task(
                quote_no=None, customer_name="Acme", customer_key=None, assigned_to="x",
                due_date="2026-10-05", priority="URGENT", reason="", notes="",
                requires_external_contact=False, username="md1", role="md",
            )

    def test_updating_status_transitions_and_appending_notes_never_overwrites_existing_notes(self, task_store):
        task = task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="desk1",
            due_date="2026-10-05", priority="MEDIUM", reason="", notes="initial note",
            requires_external_contact=False, username="md1", role="md",
        )
        updated = task_store.update_task(task.task_id, "md1", "md", append_note="called, no answer")
        assert "initial note" in updated.notes
        assert "called, no answer" in updated.notes

    def test_completing_a_task_is_audited(self, task_store):
        task = task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="desk1",
            due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
            requires_external_contact=False, username="md1", role="md",
        )
        completed = task_store.update_task(task.task_id, "desk1_user", "desk1", status=COMPLETED)
        assert completed.status == COMPLETED
        assert completed.history[-1]["changes"]["status"] == {"from": TASK_PENDING, "to": COMPLETED}

    def test_a_genuine_no_op_update_never_adds_a_spurious_history_entry(self, task_store):
        task = task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="desk1",
            due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
            requires_external_contact=False, username="md1", role="md",
        )
        before = len(task.history)
        task_store.update_task(task.task_id, "md1", "md", status=TASK_PENDING)  # same status — no real change
        assert len(task_store.get(task.task_id).history) == before

    def test_unknown_task_id_raises(self, task_store):
        with pytest.raises(KeyError):
            task_store.update_task("nope", "md1", "md", status=CANCELLED)


# ---------------------------------------------------------------------------
# D. Duplicate task and notification prevention
# ---------------------------------------------------------------------------


class TestDuplicatePrevention:
    def test_a_quotation_with_an_open_task_never_gets_a_second_one_from_the_sweep(self, task_store):
        task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="desk1",
            due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
            requires_external_contact=False, username="md1", role="md",
        )
        assert task_store.has_open_task_for_quote("Q-1/09") is True

    def test_a_completed_task_no_longer_counts_as_open(self, task_store):
        task = task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="desk1",
            due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
            requires_external_contact=False, username="md1", role="md",
        )
        task_store.update_task(task.task_id, "md1", "md", status=COMPLETED)
        assert task_store.has_open_task_for_quote("Q-1/09") is False  # a NEW cycle's task can now be created

    def test_duplicate_quotations_by_client_and_date_are_excluded_from_active_followup(self, quote_log, status_store, task_store, config_store):
        _write_quote_log(quote_log, [
            _q("Q-1/09", "Acme Ltd", "2026-09-01", created_at="2026-09-01 09:00"),
            _q("Q-2/09", "Acme Ltd", "2026-09-01", created_at="2026-09-01 10:00"),  # same client+date, later -> excluded
        ])
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["total_active_quotations"] == 1
        assert dash["excluded_duplicate_count"] == 1
        assert "Q-1/09" in dash["by_quote_no"]
        assert "Q-2/09" not in dash["by_quote_no"]

    def test_a_second_identical_internal_notification_is_deduplicated(self, cdn_file, dedup_store):
        first = push_internal_notification(["desk1"], "quotation_expired", "t", "m", {}, dedup_key="k1", dedup_store=dedup_store)
        second = push_internal_notification(["desk1"], "quotation_expired", "t", "m", {}, dedup_key="k1", dedup_store=dedup_store)
        assert first is not None
        assert second is None  # a real duplicate, correctly suppressed
        with open(cdn_file, encoding="utf-8") as f:
            assert len(json.load(f)) == 1

    def test_notifications_without_a_dedup_key_are_never_deduplicated(self, cdn_file, dedup_store):
        push_internal_notification(["desk1"], "t", "t", "m", {}, dedup_key=None, dedup_store=dedup_store)
        push_internal_notification(["desk1"], "t", "t", "m", {}, dedup_key=None, dedup_store=dedup_store)
        with open(cdn_file, encoding="utf-8") as f:
            assert len(json.load(f)) == 2

    def test_internal_notifications_never_contain_customer_facing_send_fields(self, cdn_file, dedup_store):
        """Structural check: an internal notification record has no
        recipient email/phone field at all — it can only ever go to
        internal `to_desks`, never a customer address."""
        n = push_internal_notification(["desk1"], "t", "t", "m", {"quote_no": "Q-1"}, dedup_key="k2", dedup_store=dedup_store)
        assert "to_desks" in n
        assert "email" not in n and "phone" not in n and "whatsapp" not in n


# ---------------------------------------------------------------------------
# E. Quotation-to-order conversion and duplicate prevention
# ---------------------------------------------------------------------------


class TestConversion:
    def test_converting_an_accepted_quotation_succeeds_and_is_audited(self, quote_log, status_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", "2026-09-01", grand_total=55000)])
        status_store.set_status("Q-1/09", ACCEPTED, "md1", "md")
        result = convert_quotation_to_order("Q-1/09", "INV-2026-0912", "md1", "md", store=status_store)
        assert result["status"] == CONVERTED
        assert result["order_reference"] == "INV-2026-0912"
        assert result["quotation_grand_total"] == 55000

    def test_converting_a_nonexistent_quotation_fails(self, quote_log, status_store):
        _write_quote_log(quote_log, [])
        with pytest.raises(QuotationNotFoundError):
            convert_quotation_to_order("Q-NOPE/09", "INV-1", "md1", "md", store=status_store)

    def test_converting_twice_is_rejected_never_a_duplicate_conversion(self, quote_log, status_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", "2026-09-01")])
        status_store.set_status("Q-1/09", ACCEPTED, "md1", "md")
        convert_quotation_to_order("Q-1/09", "INV-1", "md1", "md", store=status_store)
        with pytest.raises(AlreadyConvertedError):
            convert_quotation_to_order("Q-1/09", "INV-2", "md1", "md", store=status_store)

    def test_converting_a_rejected_quotation_is_refused(self, quote_log, status_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", "2026-09-01")])
        status_store.set_status("Q-1/09", REJECTED, "md1", "md")
        with pytest.raises(ConversionNotAllowedError):
            convert_quotation_to_order("Q-1/09", "INV-1", "md1", "md", store=status_store)

    def test_converting_a_pending_quotation_requires_an_explicit_override_note(self, quote_log, status_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", "2026-09-01")])
        with pytest.raises(ConversionNotAllowedError):
            convert_quotation_to_order("Q-1/09", "INV-1", "md1", "md", notes="", store=status_store)
        # With an explicit reason, it is allowed.
        result = convert_quotation_to_order("Q-1/09", "INV-1", "md1", "md", notes="verbal confirmation received", store=status_store)
        assert result["status"] == CONVERTED

    def test_a_blank_order_reference_is_rejected_never_fabricated(self, quote_log, status_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", "2026-09-01")])
        status_store.set_status("Q-1/09", ACCEPTED, "md1", "md")
        with pytest.raises(ValueError):
            convert_quotation_to_order("Q-1/09", "   ", "md1", "md", store=status_store)

    def test_conversion_requires_an_allowed_role(self, quote_log, status_store):
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", "2026-09-01")])
        status_store.set_status("Q-1/09", ACCEPTED, "md1", "md")
        with pytest.raises(UnauthorizedFollowUpChangeError):
            convert_quotation_to_order("Q-1/09", "INV-1", "desk4_user", "desk4", store=status_store)

    def test_no_conversion_ever_happens_automatically_merely_from_age_or_expiry(self, quote_log, status_store, task_store, config_store):
        """Section 4's explicit prohibition — build_followup_dashboard and
        the expiry sweep are both READ/CLASSIFY-only; neither ever calls
        convert_quotation_to_order. Structural check on the real source."""
        import inspect

        import agent_core.quotation_followup.followup_engine as engine_mod

        src = inspect.getsource(engine_mod)
        assert "convert_quotation_to_order" not in src
        assert "mark_converted" not in src


# ---------------------------------------------------------------------------
# F. Customer identity and permission checks
# ---------------------------------------------------------------------------


class TestCustomerIdentityAndPermissions:
    def test_quotation_detail_never_creates_or_merges_a_customer_identity(self):
        """Structural check: the service layer only ever calls read-only
        customer_history functions (build_customer_context/
        compute_customer_key) — never resolve_or_create_canonical_customer
        or any merge function."""
        import inspect

        import services.quotation_followup_service as svc

        src = inspect.getsource(svc)
        assert "resolve_or_create_canonical_customer" not in src
        assert "merge_customer" not in src

    def test_dashboard_rejects_a_role_outside_md_desk1_desk2(self):
        from services.quotation_followup_service import get_dashboard

        with pytest.raises(PermissionError):
            get_dashboard("desk4")

    def test_config_changes_are_md_only_narrower_than_task_roles(self, config_store):
        with pytest.raises(UnauthorizedFollowUpConfigChangeError):
            config_store.update("desk1", "desk1_user", auto_task_creation_enabled=True)
        # md succeeds.
        cfg = config_store.update("md", "md1", auto_task_creation_enabled=True)
        assert cfg.auto_task_creation_enabled is True


# ---------------------------------------------------------------------------
# G. Audit history
# ---------------------------------------------------------------------------


class TestAuditHistory:
    def test_config_changes_are_audited_with_who_and_what(self, config_store):
        cfg = config_store.update("md", "md1", expiry_warning_days=14)
        assert len(cfg.history) == 1
        assert cfg.history[0]["username"] == "md1"
        assert cfg.history[0]["changes"] == {"expiry_warning_days": 14}

    def test_task_history_captures_every_real_field_change(self, task_store):
        task = task_store.create_task(
            quote_no="Q-1/09", customer_name="Acme Ltd", customer_key=None, assigned_to="desk1",
            due_date="2026-10-05", priority="MEDIUM", reason="", notes="",
            requires_external_contact=False, username="md1", role="md",
        )
        task_store.update_task(task.task_id, "md1", "md", assigned_to="desk2", priority="HIGH")
        rec = task_store.get(task.task_id)
        changes = rec.history[-1]["changes"]
        assert changes["assigned_to"] == {"from": "desk1", "to": "desk2"}
        assert changes["priority"] == {"from": "MEDIUM", "to": "HIGH"}


# ---------------------------------------------------------------------------
# H. Kill Switch and safety defaults
# ---------------------------------------------------------------------------


class TestKillSwitchAndSafetyDefaults:
    def test_sweep_is_skipped_entirely_when_kill_switch_is_active(self, monkeypatch, tmp_path):
        monkeypatch.setattr("agent_core.quotation_followup.followup_config_store.get_followup_config_store", lambda: FollowUpConfigStore(store_dir=tmp_path / "cfg"))
        monkeypatch.setattr("agent_core.quotation_followup.quotation_status_store.get_quotation_status_store", lambda: QuotationStatusStore(store_dir=tmp_path / "st"))
        monkeypatch.setattr("agent_core.quotation_followup.followup_task_store.get_followup_task_store", lambda: FollowUpTaskStore(store_dir=tmp_path / "tk"))

        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = True

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())

        import services.quotation_followup_service as svc

        result = svc.sweep_now("md", "md1")
        assert result["status"] == "skipped"
        assert "kill switch" in result["reason"].lower()
        assert result["expired"] == []
        assert result["tasks_created"] == []

    def test_auto_task_creation_defaults_to_disabled(self, config_store):
        assert config_store.get().auto_task_creation_enabled is False

    def test_when_auto_task_creation_is_enabled_the_sweep_creates_a_real_internal_task_only(self, quote_log, monkeypatch, tmp_path, cdn_file):
        status_store = QuotationStatusStore(store_dir=tmp_path / "status")
        task_store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        config_store = FollowUpConfigStore(store_dir=tmp_path / "config")
        config_store.update("md", "md1", auto_task_creation_enabled=True, auto_task_days_after_send=3)

        old_enough = (TODAY - timedelta(days=5)).isoformat()
        _write_quote_log(quote_log, [_q("Q-1/09", "Acme Ltd", old_enough)])

        monkeypatch.setattr("agent_core.quotation_followup.followup_config_store.get_followup_config_store", lambda: config_store)
        monkeypatch.setattr("agent_core.quotation_followup.quotation_status_store.get_quotation_status_store", lambda: status_store)
        monkeypatch.setattr("agent_core.quotation_followup.followup_task_store.get_followup_task_store", lambda: task_store)
        monkeypatch.setattr("agent_core.quotation_followup.report_date.today_ist", lambda: TODAY)
        # Isolate the notification dedup store too — sweep_now() calls
        # push_internal_notification() without an explicit dedup_store,
        # which otherwise defaults to the real data/quotation_followup/
        # notification_dedup.json path even inside this isolated test.
        monkeypatch.setattr("agent_core.quotation_followup.internal_notifications.get_dedup_store", lambda: _DedupStore(store_dir=tmp_path / "dedup"))

        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())

        import services.quotation_followup_service as svc

        result = svc.sweep_now("md", "md1")
        assert len(result["tasks_created"]) == 1
        real_task = task_store.get(result["tasks_created"][0])
        assert real_task.source == "system:auto_rule"
        assert real_task.quote_no == "Q-1/09"

        # A second sweep the same day never creates a second task for the same quotation.
        result2 = svc.sweep_now("md", "md1")
        assert result2["tasks_created"] == []


# ---------------------------------------------------------------------------
# I. Stale or missing quotation data
# ---------------------------------------------------------------------------


class TestStaleOrMissingData:
    def test_a_missing_quote_log_file_is_an_honest_empty_list_never_an_error(self, tmp_path, monkeypatch):
        monkeypatch.setattr(quotation_source, "QUOTE_LOG_PATH", tmp_path / "does_not_exist.json")
        assert quotation_source.load_quotations() == []

    def test_a_malformed_quote_log_file_is_an_honest_empty_list_never_a_crash(self, tmp_path, monkeypatch):
        path = tmp_path / "corrupt.json"
        path.write_text("{not valid json", encoding="utf-8")
        monkeypatch.setattr(quotation_source, "QUOTE_LOG_PATH", path)
        assert quotation_source.load_quotations() == []

    def test_a_quotation_with_no_parseable_date_gets_no_fabricated_validity_date(self, quote_log, status_store, task_store, config_store):
        rows = [_q("Q-1/09", "Acme Ltd", "not-a-date")]
        _write_quote_log(quote_log, rows)
        dash = build_followup_dashboard(config_store.get(), TODAY, status_store, task_store)
        assert dash["by_quote_no"]["Q-1/09"]["validity_date"] is None
        assert dash["by_quote_no"]["Q-1/09"]["days_to_expiry"] is None
        # Never classified as EXPIRED from an unknown date — stays PENDING, honestly.
        assert dash["by_quote_no"]["Q-1/09"]["status"] == PENDING

    def test_get_quotation_detail_for_an_unknown_quote_no_raises_not_fabricates(self):
        from services.quotation_followup_service import get_quotation_detail

        with pytest.raises(KeyError):
            get_quotation_detail("Q-DOES-NOT-EXIST/09", "md")
