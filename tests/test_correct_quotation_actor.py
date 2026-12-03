"""Hermetic tests for scripts/correct_quotation_actor.py — the one-off
correction for the login-picker-bug actor misattribution (2026-12-03).

Never touches data/quotations/ or data/audit_log/: QUOTE_LOG, QUOTATIONS_DIR
and BACKUP_ROOT are all patched to a tmp_path per test, and the audit log is
already isolated to a tmp dir by tests/conftest.py's autouse fixture.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
for p in (str(REPO_ROOT), str(REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import correct_quotation_actor as cqa  # noqa: E402
from agent_core.integrations.audit_log import get_audit_log  # noqa: E402


def _seed_log(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries), encoding="utf-8")


class TestApplyCorrection(unittest.TestCase):
    def test_updates_the_matching_record_and_returns_the_prior_actor(self):
        log = [
            {"quote_no": "Q-24", "last_edited_by": "desk2 (desk2) - Priyanshu"},
            {"quote_no": "Q-25", "last_edited_by": "desk2 (desk2) - Priyanshu"},
        ]
        old = cqa.apply_correction(log, "Q-24", "desk2 (desk2) - Mani")
        self.assertEqual(old, "desk2 (desk2) - Priyanshu")
        self.assertEqual(log[0]["last_edited_by"], "desk2 (desk2) - Mani")
        # The other record is untouched.
        self.assertEqual(log[1]["last_edited_by"], "desk2 (desk2) - Priyanshu")

    def test_returns_none_and_leaves_the_log_unchanged_for_an_unknown_quote_no(self):
        log = [{"quote_no": "Q-24", "last_edited_by": "desk2 (desk2) - Priyanshu"}]
        before = json.dumps(log)
        old = cqa.apply_correction(log, "Q-999", "desk2 (desk2) - Mani")
        self.assertIsNone(old)
        self.assertEqual(json.dumps(log), before)


class TestMain(unittest.TestCase):
    def _run_main(self, tmp_path: Path, seed_entries: list[dict]):
        quotations_dir = tmp_path / "quotations"
        quote_log = quotations_dir / "quote_log.json"
        backup_root = tmp_path / "backups"
        _seed_log(quote_log, seed_entries)

        with patch.object(cqa, "QUOTATIONS_DIR", str(quotations_dir)), \
             patch.object(cqa, "QUOTE_LOG", str(quote_log)), \
             patch.object(cqa, "BACKUP_ROOT", str(backup_root)):
            cqa.main()

        return quote_log, backup_root

    def test_corrects_every_confirmed_record_and_leaves_everything_else_alone(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            seed = [
                {"quote_no": c["quote_no"], "last_edited_by": "ROLE (role) - Priyanshu", "client": "Real Client"}
                for c in cqa.CORRECTIONS
            ]
            # An unrelated real record that must never be touched.
            seed.append({"quote_no": "Q-001", "last_edited_by": "desk2 (desk2) - Priyanshu", "client": "Autoliv Mysore"})

            quote_log, backup_root = self._run_main(tmp_path, seed)

            updated = json.loads(quote_log.read_text(encoding="utf-8"))
            by_no = {e["quote_no"]: e for e in updated}

            for correction in cqa.CORRECTIONS:
                self.assertEqual(by_no[correction["quote_no"]]["last_edited_by"], correction["corrected_actor"])

            # Untouched — never in CORRECTIONS.
            self.assertEqual(by_no["Q-001"]["last_edited_by"], "desk2 (desk2) - Priyanshu")

            # A backup of the ORIGINAL (pre-correction) state was made.
            self.assertTrue(backup_root.exists())
            backups = list(backup_root.iterdir())
            self.assertEqual(len(backups), 1)
            backed_up_log = json.loads((backups[0] / "quote_log.json").read_text(encoding="utf-8"))
            backed_up_by_no = {e["quote_no"]: e for e in backed_up_log}
            for correction in cqa.CORRECTIONS:
                self.assertEqual(backed_up_by_no[correction["quote_no"]]["last_edited_by"], "ROLE (role) - Priyanshu")

    def test_writes_one_append_only_actor_corrected_audit_entry_per_record_never_touching_prior_entries(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            seed = [{"quote_no": c["quote_no"], "last_edited_by": "ROLE (role) - Priyanshu"} for c in cqa.CORRECTIONS]

            # A pre-existing, unrelated audit entry that must survive byte-for-byte.
            pre_existing = get_audit_log().append(actor="desk1 (desk1) - Priyanshu", action="quotation.created", details={"item_id": "QP-04/04/2026"})

            self._run_main(tmp_path, seed)

            entries = get_audit_log().list_all()
            # Newest first: the pre-existing entry must still be there, unaltered.
            matching_pre_existing = [e for e in entries if e["seq"] == pre_existing["seq"]]
            self.assertEqual(len(matching_pre_existing), 1)
            self.assertEqual(matching_pre_existing[0], pre_existing)

            corrections_logged = [e for e in entries if e["action"] == "quotation.actor_corrected"]
            self.assertEqual(len(corrections_logged), len(cqa.CORRECTIONS))
            by_item = {e["details"]["item_id"]: e for e in corrections_logged}
            for correction in cqa.CORRECTIONS:
                entry = by_item[correction["quote_no"]]
                self.assertEqual(entry["actor"], "system (Priyanshu)")
                self.assertEqual(entry["details"]["corrected_actor"], correction["corrected_actor"])
                self.assertEqual(entry["details"]["original_actor"], "ROLE (role) - Priyanshu")
                self.assertEqual(entry["details"]["original_seqs"], correction["original_seqs"])
                self.assertEqual(entry["details"]["confirmed_by"], "Priyanshu")
                self.assertIn("picker", entry["details"]["reason"])

            # The whole chain — old entry plus every new one — is still valid:
            # proves nothing was rewritten, only appended.
            result = get_audit_log().verify_chain()
            self.assertTrue(result["valid"], result)

    def test_a_quote_no_not_present_in_quote_log_is_reported_as_missing_not_invented(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Seed only SOME of the confirmed records — the rest must be
            # reported missing, never silently created.
            seed = [{"quote_no": cqa.CORRECTIONS[0]["quote_no"], "last_edited_by": "ROLE (role) - Priyanshu"}]

            quote_log, _ = self._run_main(tmp_path, seed)

            updated = json.loads(quote_log.read_text(encoding="utf-8"))
            self.assertEqual(len(updated), 1)  # no record was invented
            self.assertEqual(updated[0]["last_edited_by"], cqa.CORRECTIONS[0]["corrected_actor"])

            corrections_logged = [e for e in get_audit_log().list_all() if e["action"] == "quotation.actor_corrected"]
            self.assertEqual(len(corrections_logged), 1)


if __name__ == "__main__":
    unittest.main()
