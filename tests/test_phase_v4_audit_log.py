"""MASTER TASK v4, Phase 7 — the hash-chained, append-only audit log."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.integrations.audit_log import AuditLog, GENESIS_HASH, record_decision


class TestAppendAndList:
    def test_first_entry_chains_to_the_genesis_hash(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        entry = log.append("md_user", "rfq.approved", {"item_id": "d1"})
        assert entry["seq"] == 0
        assert entry["prev_hash"] == GENESIS_HASH
        assert len(entry["entry_hash"]) == 64

    def test_second_entry_chains_to_the_first_entrys_hash(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        first = log.append("md_user", "rfq.approved", {"item_id": "d1"})
        second = log.append("md_user", "rfq.rejected", {"item_id": "d2"})
        assert second["prev_hash"] == first["entry_hash"]
        assert second["seq"] == 1

    def test_list_all_returns_newest_first(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        log.append("md_user", "rfq.approved", {"item_id": "d1"})
        log.append("md_user", "rfq.rejected", {"item_id": "d2"})
        entries = log.list_all()
        assert [e["action"] for e in entries] == ["rfq.rejected", "rfq.approved"]

    def test_list_all_respects_limit_and_offset(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        for i in range(5):
            log.append("md_user", "rfq.approved", {"item_id": f"d{i}"})
        page = log.list_all(limit=2, offset=1)
        assert len(page) == 2
        assert page[0]["details"]["item_id"] == "d3"

    def test_persists_across_instances(self, tmp_path):
        log1 = AuditLog(log_dir=tmp_path)
        log1.append("md_user", "rfq.approved", {"item_id": "d1"})
        log2 = AuditLog(log_dir=tmp_path)
        assert len(log2.list_all()) == 1

    def test_file_is_genuinely_append_only_not_rewritten(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        log.append("md_user", "rfq.approved", {"item_id": "d1"})
        with open(log._path, encoding="utf-8") as f:
            lines_before = f.readlines()
        log.append("md_user", "rfq.rejected", {"item_id": "d2"})
        with open(log._path, encoding="utf-8") as f:
            lines_after = f.readlines()
        assert lines_after[: len(lines_before)] == lines_before
        assert len(lines_after) == len(lines_before) + 1


class TestVerifyChain:
    def test_an_empty_log_is_valid(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        result = log.verify_chain()
        assert result == {"valid": True, "total_entries": 0, "broken_at_seq": None, "reason": None}

    def test_a_real_untampered_chain_is_valid(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        for i in range(5):
            log.append("md_user", "rfq.approved", {"item_id": f"d{i}"})
        result = log.verify_chain()
        assert result["valid"] is True
        assert result["total_entries"] == 5

    def test_tampering_with_an_entrys_content_breaks_the_chain(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        log.append("md_user", "rfq.approved", {"item_id": "d1"})
        log.append("md_user", "rfq.rejected", {"item_id": "d2"})
        log.append("md_user", "rfq.approved", {"item_id": "d3"})

        # Simulate real tampering — rewrite one line's content, keep its
        # stored hash fields unchanged (as a naive attacker editing the
        # file directly would).
        lines = log._path.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[1])
        tampered["details"]["item_id"] = "TAMPERED"
        lines[1] = json.dumps(tampered)
        log._path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        result = log.verify_chain()
        assert result["valid"] is False
        assert result["broken_at_seq"] == 1

    def test_deleting_an_entry_breaks_the_chain(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        log.append("md_user", "rfq.approved", {"item_id": "d1"})
        log.append("md_user", "rfq.rejected", {"item_id": "d2"})
        log.append("md_user", "rfq.approved", {"item_id": "d3"})

        lines = log._path.read_text(encoding="utf-8").splitlines()
        del lines[1]  # remove the middle entry entirely
        log._path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        result = log.verify_chain()
        assert result["valid"] is False

    def test_reordering_entries_breaks_the_chain(self, tmp_path):
        log = AuditLog(log_dir=tmp_path)
        log.append("md_user", "rfq.approved", {"item_id": "d1"})
        log.append("md_user", "rfq.rejected", {"item_id": "d2"})

        lines = log._path.read_text(encoding="utf-8").splitlines()
        lines.reverse()
        log._path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        result = log.verify_chain()
        assert result["valid"] is False


class TestRecordDecision:
    def test_records_a_decision_with_the_standard_action_shape(self, tmp_path):
        import agent_core.integrations.audit_log as audit_log_module
        from unittest.mock import patch

        with patch.object(audit_log_module, "_LOG", AuditLog(log_dir=tmp_path)):
            entry = record_decision("rfq", "d1", "approved", "md_user", reason=None, extra={"quote_no": "Q-1"})
        assert entry["action"] == "rfq.approved"
        assert entry["actor"] == "md_user"
        assert entry["details"]["item_id"] == "d1"
        assert entry["details"]["quote_no"] == "Q-1"

    def test_records_a_reason_when_given(self, tmp_path):
        import agent_core.integrations.audit_log as audit_log_module
        from unittest.mock import patch

        with patch.object(audit_log_module, "_LOG", AuditLog(log_dir=tmp_path)):
            entry = record_decision("challan", "d2", "rejected", "md_user", reason="wrong items detected")
        assert entry["details"]["reason"] == "wrong items detected"
