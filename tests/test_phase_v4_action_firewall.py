"""MASTER TASK v4, Phase 7 — Action Firewall.

Two kinds of test here: the classifier's own logic, and a REAL static
scan of this repo's actual source files proving the two named-forbidden
primitives ("payouts, deletes, Tally writes") genuinely have no
implementation anywhere — not merely asserted by the registry, verified
against the real codebase on every test run.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.operations.action_firewall import (
    ActionTier,
    ForbiddenActionError,
    UnknownActionError,
    all_registered_actions,
    classify,
    enforce,
    is_forbidden,
)


class TestClassify:
    def test_a_safe_action(self):
        assert classify("rfq.save_draft") is ActionTier.SAFE

    def test_a_consequential_action(self):
        assert classify("rfq.approve_draft") is ActionTier.CONSEQUENTIAL

    def test_a_forbidden_action(self):
        assert classify("tally.write") is ActionTier.FORBIDDEN

    def test_every_phase_1_to_6_approve_action_is_consequential(self):
        for action_id in (
            "rfq.approve_draft",
            "payment_chaser.approve_draft",
            "challan.approve_draft",
            "tender.approve_draft",
            "whatsapp_outbound.approve_draft",
        ):
            assert classify(action_id) is ActionTier.CONSEQUENTIAL

    def test_every_phase_1_to_6_save_or_reject_action_is_safe(self):
        for action_id in (
            "rfq.save_draft",
            "rfq.reject_draft",
            "payment_chaser.reject_draft",
            "challan.extract",
            "challan.reject_draft",
            "tender.parse",
            "tender.reject_draft",
            "whatsapp_outbound.queue_draft",
            "whatsapp_outbound.reject_draft",
        ):
            assert classify(action_id) is ActionTier.SAFE

    def test_an_unregistered_action_raises_rather_than_defaulting_to_safe(self):
        with pytest.raises(UnknownActionError):
            classify("some_new_action_nobody_registered")

    def test_falls_back_to_the_pre_existing_forbidden_action_types_set(self):
        assert classify("PAYMENTS") is ActionTier.FORBIDDEN
        assert classify("TALLY_WRITES") is ActionTier.FORBIDDEN


class TestIsForbidden:
    def test_true_for_a_forbidden_action(self):
        assert is_forbidden("payout.bank_transfer") is True

    def test_false_for_a_safe_or_consequential_action(self):
        assert is_forbidden("rfq.save_draft") is False
        assert is_forbidden("rfq.approve_draft") is False

    def test_false_not_an_error_for_an_unregistered_action(self):
        assert is_forbidden("nonexistent_action") is False


class TestEnforce:
    def test_raises_for_every_forbidden_action_regardless_of_role_context(self):
        for action_id in ("tally.write", "tally.alter_voucher", "tally.create_voucher", "tally.delete_voucher",
                          "payout.bank_transfer", "payout.disburse", "payout.direct_payment"):
            with pytest.raises(ForbiddenActionError):
                enforce(action_id)

    def test_does_not_raise_for_a_safe_or_consequential_action(self):
        enforce("rfq.save_draft")
        enforce("rfq.approve_draft")


class TestRegistryCompleteness:
    def test_every_registered_action_has_exactly_one_tier(self):
        registry = all_registered_actions()
        assert len(registry) > 0
        for action_id, tier in registry.items():
            assert classify(action_id) == tier


# ---------------------------------------------------------------------------
# Real static repo scans — the actual safety guarantee, not just the
# registry's own say-so.
# ---------------------------------------------------------------------------

_SCAN_DIRS = ["agent_core", "fastapi_service", "utils", "server/src"]
_SCAN_EXTENSIONS = {".py", ".ts", ".tsx"}
_EXCLUDE_DIRS = {"node_modules", "__pycache__", ".venv", "tests", "dist", ".next"}


def _iter_source_files():
    for scan_dir in _SCAN_DIRS:
        base = REPO_ROOT / scan_dir
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in _SCAN_EXTENSIONS:
                continue
            if any(part in _EXCLUDE_DIRS for part in path.parts):
                continue
            yield path


class TestNoTallyWriteCapabilityExists:
    def test_every_real_tallyrequest_in_the_codebase_is_export_never_import(self):
        """The one real network path to Tally (utils/tally_connector.py's
        _post/_send_raw) is only ever fed an XML body whose TALLYREQUEST
        is "Export Data"/"EXPORT" — never "Import Data" (Tally's own
        write verb). A single real Import Data anywhere would be a
        structural Tally-write capability this task's hard safety rule
        forbids."""
        pattern = re.compile(r"<TALLYREQUEST>\s*([^<]+?)\s*</TALLYREQUEST>", re.IGNORECASE)
        found_any = False
        for path in _iter_source_files():
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for match in pattern.finditer(text):
                found_any = True
                value = match.group(1).strip().upper()
                assert value in ("EXPORT DATA", "EXPORT"), f"{path}: non-export TALLYREQUEST found: {match.group(1)!r}"
        assert found_any, "expected to find at least one real TALLYREQUEST in the codebase — scan may be misconfigured"

    def test_no_alter_or_create_voucher_xml_verb_appears_anywhere(self):
        dangerous = re.compile(r"ALTERLEDGER|<TALLYREQUEST>\s*Import", re.IGNORECASE)
        for path in _iter_source_files():
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            assert not dangerous.search(text), f"{path}: a Tally write/alter verb was found"


class TestNoPayoutCapabilityExists:
    def test_no_bank_transfer_or_payment_gateway_code_path_exists(self):
        """payment_mode (NEFT/RTGS/UPI/etc) fields are real but are only
        ever METADATA on a manually-recorded received-payment entry
        (desk3's Outstanding Update form) — never an instruction to
        actually move money. This scans for an actual transfer/payout/
        gateway API capability, not that harmless metadata field."""
        dangerous = re.compile(r"\b(bank_transfer|payout|neft_transfer|rtgs_transfer|disburse|payment_gateway|razorpay|upi_transfer)\s*\(", re.IGNORECASE)
        for path in _iter_source_files():
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            assert not dangerous.search(text), f"{path}: a payout/bank-transfer function call was found"
