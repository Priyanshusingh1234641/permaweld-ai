"""Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring.

All tests use isolated tmp directories/fixtures and monkeypatched data
sources — never the real production outstanding_data.xlsx,
outstanding_entries.xlsx, tally_historical_store.json,
data/quotation_followup/, or data/cross_desk_notifications.json. No real
customer message (email/WhatsApp) is ever sent — the automated path only
ever produces internal notifications/tasks, and no code anywhere in this
test file calls an email/WhatsApp sender.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.collection_intelligence import cash_visibility, receipts_source  # noqa: E402
from agent_core.collection_intelligence.collection_config_store import (  # noqa: E402
    CollectionConfigStore,
    UnauthorizedCollectionConfigChangeError,
)
from agent_core.quotation_followup.followup_task_store import (  # noqa: E402
    COLLECTION_TASK,
    QUOTATION_TASK,
    FollowUpTaskStore,
    UnauthorizedTaskChangeError,
)
from agent_core.quotation_followup.internal_notifications import _DedupStore  # noqa: E402

TODAY = date(2026, 9, 30)


# ---------------------------------------------------------------------------
# cash_visibility
# ---------------------------------------------------------------------------


def _outstanding_df(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if "due_date" in df.columns:
        df["due_date"] = pd.to_datetime(df["due_date"], errors="coerce")
    return df


class TestCashVisibility:
    def test_buckets_real_bills_by_real_due_date(self, monkeypatch):
        rows = [
            {"client_name": "A", "pending_amount": 1000, "due_date": (TODAY - timedelta(days=5)).isoformat()},  # overdue
            {"client_name": "B", "pending_amount": 2000, "due_date": (TODAY + timedelta(days=3)).isoformat()},  # due_0_7
            {"client_name": "C", "pending_amount": 3000, "due_date": (TODAY + timedelta(days=10)).isoformat()},  # due_8_15
            {"client_name": "D", "pending_amount": 4000, "due_date": (TODAY + timedelta(days=25)).isoformat()},  # due_16_30
            {"client_name": "E", "pending_amount": 5000, "due_date": (TODAY + timedelta(days=45)).isoformat()},  # due_31_60
            {"client_name": "F", "pending_amount": 6000, "due_date": (TODAY + timedelta(days=90)).isoformat()},  # due_60_plus
        ]
        monkeypatch.setattr("smart_accounts.load_outstanding", lambda: _outstanding_df(rows))
        result = cash_visibility.compute_near_term_cash_visibility(TODAY)

        assert result["status"] == "AVAILABLE"
        by_key = {b["label"]: b for b in result["buckets"]}
        amounts = {b["amount"] for b in result["buckets"]}
        assert 1000.0 in amounts and 2000.0 in amounts and 6000.0 in amounts
        assert result["total_scheduled_amount"] == 21000.0
        assert result["excluded_unknown_due_date"]["bill_count"] == 0

    def test_a_bill_due_today_is_not_overdue(self, monkeypatch):
        rows = [{"client_name": "A", "pending_amount": 500, "due_date": TODAY.isoformat()}]
        monkeypatch.setattr("smart_accounts.load_outstanding", lambda: _outstanding_df(rows))
        result = cash_visibility.compute_near_term_cash_visibility(TODAY)
        buckets = {b["label"]: b["amount"] for b in result["buckets"]}
        assert buckets["Already overdue (past due date)"] == 0.0
        assert buckets["Due within 7 days"] == 500.0

    def test_missing_due_date_is_excluded_and_reported_never_guessed(self, monkeypatch):
        rows = [
            {"client_name": "A", "pending_amount": 1000, "due_date": (TODAY + timedelta(days=1)).isoformat()},
            {"client_name": "B", "pending_amount": 7000, "due_date": None},
        ]
        monkeypatch.setattr("smart_accounts.load_outstanding", lambda: _outstanding_df(rows))
        result = cash_visibility.compute_near_term_cash_visibility(TODAY)
        assert result["excluded_unknown_due_date"] == {"amount": 7000.0, "bill_count": 1}
        assert result["total_scheduled_amount"] == 1000.0  # the unknown-due-date bill is never silently included

    def test_no_outstanding_data_is_data_not_available_never_a_fabricated_zero(self, monkeypatch):
        monkeypatch.setattr("smart_accounts.load_outstanding", lambda: pd.DataFrame())
        result = cash_visibility.compute_near_term_cash_visibility(TODAY)
        assert result["status"] == "DATA_NOT_AVAILABLE"


# ---------------------------------------------------------------------------
# receipts_source
# ---------------------------------------------------------------------------


class TestReceiptsSource:
    def test_no_manual_entries_file_returns_empty_not_an_error(self, monkeypatch, tmp_path):
        monkeypatch.setattr(receipts_source, "OUTSTANDING_ENTRIES_FILE", tmp_path / "does_not_exist.xlsx")
        assert receipts_source.get_manual_payment_entries("Acme Ltd") == []

    def test_manual_entries_are_read_real_and_filtered_by_customer(self, monkeypatch, tmp_path):
        path = tmp_path / "outstanding_entries.xlsx"
        df = pd.DataFrame([
            {"Date": "2026-09-01", "Client": "Acme Ltd", "Invoice No": "INV-1", "Amount Received": 5000,
             "Payment Mode": "NEFT", "Transaction No": "TXN1", "Remarks": "", "Saved At": "2026-09-01 10:00"},
            {"Date": "2026-09-02", "Client": "Other Co", "Invoice No": "INV-2", "Amount Received": 1000,
             "Payment Mode": "Cash", "Transaction No": "", "Remarks": "", "Saved At": "2026-09-02 11:00"},
        ])
        df.to_excel(path, sheet_name="Payment Updates", index=False)
        monkeypatch.setattr(receipts_source, "OUTSTANDING_ENTRIES_FILE", path)

        entries = receipts_source.get_manual_payment_entries("Acme Ltd")
        assert len(entries) == 1
        assert entries[0]["client"] == "Acme Ltd"
        assert entries[0]["amount_received"] == 5000.0
        assert entries[0]["source"] == "manual_entry_desk3"

    def test_manual_entries_filter_is_exact_normalized_name_not_fuzzy(self, monkeypatch, tmp_path):
        path = tmp_path / "outstanding_entries.xlsx"
        df = pd.DataFrame([
            {"Date": "2026-09-01", "Client": "Acme Ltd", "Invoice No": "INV-1", "Amount Received": 5000,
             "Payment Mode": "NEFT", "Transaction No": "", "Remarks": "", "Saved At": ""},
        ])
        df.to_excel(path, sheet_name="Payment Updates", index=False)
        monkeypatch.setattr(receipts_source, "OUTSTANDING_ENTRIES_FILE", path)
        assert receipts_source.get_manual_payment_entries("Acme Industries") == []
        assert len(receipts_source.get_manual_payment_entries("  acme ltd  ")) == 1  # same normalization as compute_customer_key

    def test_tally_receipt_events_come_from_the_real_existing_timeline(self, monkeypatch):
        from agent_core.tally_history.store import TallyHistoricalStore

        fake_store = TallyHistoricalStore.__new__(TallyHistoricalStore)
        fake_store._records = {
            "k1": {"entity_type": "receipt", "data": {"party": "Acme Ltd", "date": "2026-09-05", "amount": 12000, "voucher_no": "RCPT-1"}},
            "k2": {"entity_type": "sales", "data": {"party": "Acme Ltd", "date": "2026-09-01", "amount": 20000, "voucher_no": "S-1"}},
        }
        fake_store._meta = {"run_log": []}
        monkeypatch.setattr("agent_core.tally_history.store.get_tally_historical_store", lambda: fake_store)

        events = receipts_source.get_tally_receipt_events("acme ltd")
        assert len(events) == 1  # only the RECEIPT event, never the unrelated SALE event
        assert events[0]["event_type"] == "RECEIPT"
        assert events[0]["amount"] == 12000.0
        assert events[0]["voucher_no"] == "RCPT-1"
        assert events[0]["source"] == "tally_history"

    def test_no_customer_key_returns_empty_never_a_guess(self):
        assert receipts_source.get_tally_receipt_events(None) == []

    def test_composed_receipts_never_states_bill_level_settlement_is_available(self, monkeypatch, tmp_path):
        monkeypatch.setattr(receipts_source, "OUTSTANDING_ENTRIES_FILE", tmp_path / "none.xlsx")
        monkeypatch.setattr("agent_core.tally_history.store.get_tally_historical_store", lambda: _EmptyStore())
        result = receipts_source.get_recorded_receipts("Acme Ltd")
        assert result["bill_level_settlement_available"] is False
        assert result["manual_entries"] == []
        assert result["tally_vouchers"] == []


class _EmptyStore:
    def list_all(self, entity_type=None):
        return []


# ---------------------------------------------------------------------------
# followup_task_store — Phase 59's reuse-with-extension of Phase 58's store
# ---------------------------------------------------------------------------


class TestTaskStoreDomainSeparation:
    def test_a_sales_role_can_still_create_a_quotation_task_unaffected_by_phase_59(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        task = store.create_task(
            quote_no="Q-1", customer_name="Acme", customer_key="acme", assigned_to="desk1",
            due_date="2026-10-01", priority="MEDIUM", reason="", notes="", requires_external_contact=False,
            username="d1", role="desk1", task_type=QUOTATION_TASK,
        )
        assert task.task_type == QUOTATION_TASK

    def test_an_accounts_role_cannot_create_a_quotation_task(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        with pytest.raises(UnauthorizedTaskChangeError):
            store.create_task(
                quote_no="Q-1", customer_name="Acme", customer_key="acme", assigned_to="desk3",
                due_date="2026-10-01", priority="MEDIUM", reason="", notes="", requires_external_contact=False,
                username="d3", role="desk3", task_type=QUOTATION_TASK,
            )

    def test_a_sales_role_cannot_create_a_collection_task(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        with pytest.raises(UnauthorizedTaskChangeError):
            store.create_task(
                quote_no=None, customer_name="Acme", customer_key="acme", assigned_to="desk1",
                due_date="2026-10-01", priority="MEDIUM", reason="", notes="", requires_external_contact=False,
                username="d1", role="desk1", task_type=COLLECTION_TASK,
            )

    def test_an_accounts_role_can_create_a_collection_task(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        task = store.create_task(
            quote_no=None, customer_name="Acme", customer_key="acme", assigned_to="desk3",
            due_date="2026-10-01", priority="HIGH", reason="risk", notes="", requires_external_contact=False,
            username="d3", role="desk3", task_type=COLLECTION_TASK, related_amount=45000.0,
        )
        assert task.task_type == COLLECTION_TASK
        assert task.related_amount == 45000.0
        assert task.quote_no is None

    def test_update_checks_the_stored_task_type_not_a_caller_supplied_one(self, tmp_path):
        """A desk3 caller cannot edit a quotation task by calling update_task
        directly — the role check is against task.task_type as actually
        stored, which this call has no way to override."""
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        task = store.create_task(
            quote_no="Q-1", customer_name="Acme", customer_key="acme", assigned_to="desk1",
            due_date="2026-10-01", priority="MEDIUM", reason="", notes="", requires_external_contact=False,
            username="d1", role="desk1", task_type=QUOTATION_TASK,
        )
        with pytest.raises(UnauthorizedTaskChangeError):
            store.update_task(task.task_id, "d3", "desk3", status="COMPLETED")

    def test_has_open_task_for_customer_is_scoped_by_task_type(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        store.create_task(
            quote_no="Q-1", customer_name="Acme", customer_key="acme", assigned_to="desk1",
            due_date="2026-10-01", priority="MEDIUM", reason="", notes="", requires_external_contact=False,
            username="d1", role="desk1", task_type=QUOTATION_TASK,
        )
        # A quotation task for this customer exists, but no COLLECTION task does.
        assert store.has_open_task_for_customer("acme", COLLECTION_TASK) is False
        store.create_task(
            quote_no=None, customer_name="Acme", customer_key="acme", assigned_to="desk3",
            due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
            username="d3", role="desk3", task_type=COLLECTION_TASK,
        )
        assert store.has_open_task_for_customer("acme", COLLECTION_TASK) is True

    def test_completing_a_collection_task_makes_it_no_longer_open(self, tmp_path):
        store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        task = store.create_task(
            quote_no=None, customer_name="Acme", customer_key="acme", assigned_to="desk3",
            due_date="2026-10-01", priority="HIGH", reason="", notes="", requires_external_contact=False,
            username="d3", role="desk3", task_type=COLLECTION_TASK,
        )
        store.update_task(task.task_id, "d3", "desk3", status="COMPLETED")
        assert store.has_open_task_for_customer("acme", COLLECTION_TASK) is False

    def test_legacy_stored_task_without_task_type_defaults_to_quotation(self):
        from agent_core.quotation_followup.followup_task_store import FollowUpTask

        legacy = {
            "task_id": "t1", "quote_no": "Q-1", "customer_name": "Acme", "customer_key": "acme",
            "assigned_to": "desk1", "due_date": "2026-10-01", "priority": "MEDIUM", "reason": "", "notes": "",
            "status": "PENDING", "next_follow_up_date": None, "requires_external_contact": False,
            "source": "manual", "created_by": "d1", "created_role": "desk1",
            "created_at": "2026-09-01T00:00:00", "updated_at": "2026-09-01T00:00:00",
        }
        task = FollowUpTask.from_dict(legacy)
        assert task.task_type == QUOTATION_TASK
        assert task.related_reference is None
        assert task.related_amount is None


# ---------------------------------------------------------------------------
# collection_config_store
# ---------------------------------------------------------------------------


class TestCollectionConfigStore:
    def test_only_md_can_change_config(self, tmp_path):
        store = CollectionConfigStore(store_dir=tmp_path / "cfg")
        with pytest.raises(UnauthorizedCollectionConfigChangeError):
            store.update("desk3", "u", auto_task_creation_enabled=True)

    def test_default_is_disabled(self, tmp_path):
        store = CollectionConfigStore(store_dir=tmp_path / "cfg")
        assert store.get().auto_task_creation_enabled is False

    def test_md_can_enable_and_it_persists(self, tmp_path):
        store = CollectionConfigStore(store_dir=tmp_path / "cfg")
        store.update("md", "boss", auto_task_creation_enabled=True, auto_task_min_risk="CRITICAL")
        reloaded = CollectionConfigStore(store_dir=tmp_path / "cfg")
        cfg = reloaded.get()
        assert cfg.auto_task_creation_enabled is True
        assert cfg.auto_task_min_risk == "CRITICAL"
        assert len(cfg.history) == 1

    def test_invalid_risk_level_is_rejected(self, tmp_path):
        store = CollectionConfigStore(store_dir=tmp_path / "cfg")
        with pytest.raises(ValueError):
            store.update("md", "boss", auto_task_min_risk="EXTREME")


# ---------------------------------------------------------------------------
# collection_intelligence_service — orchestration, Kill Switch, sweep idempotency
# ---------------------------------------------------------------------------


def _fake_outstanding_intel(customers):
    return {
        "status": "SUCCESS",
        "customers": customers,
        "data_authority_note": "test",
    }


class TestCollectionIntelligenceService:
    def test_dashboard_rejects_a_sales_role(self):
        from services.collection_intelligence_service import get_dashboard

        with pytest.raises(PermissionError):
            get_dashboard("desk1")

    def test_dashboard_composes_priorities_cash_visibility_and_freshness(self, monkeypatch, tmp_path):
        monkeypatch.setattr(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            lambda role: _fake_outstanding_intel([
                {"collection_priority_rank": 1, "client": "Acme Ltd", "total_outstanding": 50000, "risk": "CRITICAL", "aging": {}, "overdue_days": 40, "is_overdue": True},
            ]),
        )
        monkeypatch.setattr("smart_accounts.load_outstanding", lambda: pd.DataFrame())
        monkeypatch.setattr(
            "agent_core.quotation_followup.followup_task_store.get_followup_task_store",
            lambda: FollowUpTaskStore(store_dir=tmp_path / "tasks"),
        )
        monkeypatch.setattr(
            "agent_core.collection_intelligence.collection_config_store.get_collection_config_store",
            lambda: CollectionConfigStore(store_dir=tmp_path / "cfg"),
        )

        from services.collection_intelligence_service import get_dashboard

        result = get_dashboard("md")
        assert result["collection_priorities"][0]["client"] == "Acme Ltd"
        assert result["collection_priorities"][0]["has_open_collection_task"] is False
        assert result["cash_visibility"]["status"] == "DATA_NOT_AVAILABLE"
        assert "outstanding_freshness" in result

    def test_sweep_is_skipped_when_kill_switch_is_active(self, monkeypatch):
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = True

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())

        from services.collection_intelligence_service import sweep_now

        result = sweep_now("md", "scheduler")
        assert result == {"status": "skipped", "reason": "Automation kill switch is active.", "tasks_created": [], "notifications_sent": []}

    def test_sweep_with_auto_task_creation_disabled_is_a_pure_no_op(self, monkeypatch, tmp_path):
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        monkeypatch.setattr(
            "agent_core.collection_intelligence.collection_config_store.get_collection_config_store",
            lambda: CollectionConfigStore(store_dir=tmp_path / "cfg"),  # default: disabled
        )
        called = {"outstanding_intel": False}

        def _should_not_be_called(role):
            called["outstanding_intel"] = True
            return _fake_outstanding_intel([])

        monkeypatch.setattr(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            _should_not_be_called,
        )

        from services.collection_intelligence_service import sweep_now

        result = sweep_now("md", "scheduler")
        assert result == {"status": "completed", "tasks_created": [], "notifications_sent": []}
        assert called["outstanding_intel"] is False  # never even queries outstanding data when disabled

    def test_sweep_with_auto_task_creation_enabled_creates_tasks_only_for_high_risk(self, monkeypatch, tmp_path):
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())

        cfg_store = CollectionConfigStore(store_dir=tmp_path / "cfg")
        cfg_store.update("md", "boss", auto_task_creation_enabled=True, auto_task_min_risk="HIGH")
        monkeypatch.setattr("agent_core.collection_intelligence.collection_config_store.get_collection_config_store", lambda: cfg_store)

        task_store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        monkeypatch.setattr("agent_core.quotation_followup.followup_task_store.get_followup_task_store", lambda: task_store)

        cdn_path = tmp_path / "cdn.json"
        monkeypatch.setattr("agent_core.quotation_followup.internal_notifications.CDN_PATH", cdn_path)
        monkeypatch.setattr(
            "agent_core.quotation_followup.internal_notifications.get_dedup_store",
            lambda: _DedupStore(store_dir=tmp_path / "dedup"),
        )
        monkeypatch.setattr(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            lambda role: _fake_outstanding_intel([
                {"collection_priority_rank": 1, "client": "Critical Co", "total_outstanding": 90000, "risk": "CRITICAL"},
                {"collection_priority_rank": 2, "client": "Medium Co", "total_outstanding": 5000, "risk": "MEDIUM"},
            ]),
        )

        from services.collection_intelligence_service import sweep_now

        result = sweep_now("md", "scheduler")
        assert len(result["tasks_created"]) == 1  # only Critical Co (CRITICAL >= HIGH threshold), never Medium Co
        assert len(result["notifications_sent"]) == 1

        created = task_store.get(result["tasks_created"][0])
        assert created.customer_name == "Critical Co"
        assert created.task_type == COLLECTION_TASK
        assert created.priority == "HIGH"
        assert created.related_amount == 90000

        import json

        notifs = json.loads(cdn_path.read_text(encoding="utf-8"))
        assert len(notifs) == 1
        assert notifs[0]["from_desk"] == "collection_intelligence"
        assert notifs[0]["id"].startswith("COL_")
        assert notifs[0]["to_desks"] == ["desk3"]

    def test_sweep_is_idempotent_never_creates_a_second_open_task(self, monkeypatch, tmp_path):
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())

        cfg_store = CollectionConfigStore(store_dir=tmp_path / "cfg")
        cfg_store.update("md", "boss", auto_task_creation_enabled=True, auto_task_min_risk="HIGH")
        monkeypatch.setattr("agent_core.collection_intelligence.collection_config_store.get_collection_config_store", lambda: cfg_store)

        task_store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        monkeypatch.setattr("agent_core.quotation_followup.followup_task_store.get_followup_task_store", lambda: task_store)
        monkeypatch.setattr("agent_core.quotation_followup.internal_notifications.CDN_PATH", tmp_path / "cdn.json")
        monkeypatch.setattr(
            "agent_core.quotation_followup.internal_notifications.get_dedup_store",
            lambda: _DedupStore(store_dir=tmp_path / "dedup"),
        )
        monkeypatch.setattr(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            lambda role: _fake_outstanding_intel([
                {"collection_priority_rank": 1, "client": "Critical Co", "total_outstanding": 90000, "risk": "CRITICAL"},
            ]),
        )

        from services.collection_intelligence_service import sweep_now

        first = sweep_now("md", "scheduler")
        second = sweep_now("md", "scheduler")
        assert len(first["tasks_created"]) == 1
        assert len(second["tasks_created"]) == 0  # already has an open task — no duplicate

    def test_create_collection_task_rejects_a_sales_role(self):
        from agent_core.quotation_followup.followup_task_store import UnauthorizedTaskChangeError as StoreAuthErr
        from services.collection_intelligence_service import create_collection_task

        with pytest.raises(StoreAuthErr):
            create_collection_task(
                role="desk1", username="d1", customer_name="Acme", customer_key="acme",
                assigned_to="desk1", due_date="2026-10-01", priority="MEDIUM", reason="", notes="",
                related_reference=None, related_amount=None,
            )

    def test_update_collection_task_cannot_touch_a_quotation_task(self, monkeypatch, tmp_path):
        task_store = FollowUpTaskStore(store_dir=tmp_path / "tasks")
        monkeypatch.setattr("agent_core.quotation_followup.followup_task_store.get_followup_task_store", lambda: task_store)
        quotation_task = task_store.create_task(
            quote_no="Q-1", customer_name="Acme", customer_key="acme", assigned_to="desk1",
            due_date="2026-10-01", priority="MEDIUM", reason="", notes="", requires_external_contact=False,
            username="d1", role="desk1", task_type=QUOTATION_TASK,
        )

        from services.collection_intelligence_service import update_collection_task

        with pytest.raises(KeyError):
            update_collection_task(quotation_task.task_id, "md", "boss", status="COMPLETED")
