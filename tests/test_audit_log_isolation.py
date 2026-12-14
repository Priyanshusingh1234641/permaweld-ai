"""The audit log cannot be reached by a test or a temporary store.

THE INCIDENT, 2026-12-14. A reproduction script for Mani's awarded-entry
bug isolated its record stores with `PortalPaths.under(tmpdir)` — which
did isolate them, data/awarded.json holds zero TEST- records — and then
appended two entries to the real, permanent, hash-chained
data/audit_log/audit_log.jsonl. They named a real member of staff as the
actor, because that is the string the script passed. They could not be
removed: append-only and hash-chained is the entire point of that file,
so only a correcting entry (seq 485) could be added.

The hole: `PortalPaths.under()` redirected four JSON files, and the audit
log's path was a separate module-level singleton. "Isolated" was true of
the records and false of their audit trail.

Two independent defences are pinned here, either sufficient alone:

  1. The audit log is part of PortalPaths, so `under(tmp)` redirects it
     with everything else, and `PortalStore.for_paths()` wires the record
     file and the log from the same object.
  2. `AuditLog.append()` refuses outright when the target is the real log
     and the caller is a pytest process, and `PortalStore._audit()`
     refuses when an isolated record store is paired with the real log.

### Why these tests point `REAL_LOG_DIR` at a stand-in

A test for "writing to the real log is refused" is, by construction, a
test whose FAILURE MODE is writing to the real log. The first version of
this file called `AuditLog()` against the genuine path and relied on the
guard to stop it — and mutation-testing that guard (the right thing to
do: a guard nobody has seen fail is not known to work) promptly put
three more entries into the real permanent log, two of them naming a
real member of staff again. Seq 489 corrects them.

So `REAL_LOG_DIR` is redirected to a per-test temporary directory for
every refusal case. The guard then treats that tmpdir as "the real log"
and the assertions are unchanged, but a guard that stops working writes
to a tmpdir instead of to `data/`. One write-free test
(`test_the_real_log_dir_constant_is_the_real_path`) checks that the
constant really does name `data/audit_log` in the shipped code, so the
indirection cannot hide a wrong target.

HERMETIC, in a stronger sense than usual: every test asserts that the
REAL audit log is byte-identical before and after. Its bytes are read
(to compare) and never written. Actors are always `test_qa`, never a
real member of staff — so even an escape cannot attribute anything to a
real person.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_core.integrations.audit_log as audit_log_module
from agent_core.integrations.audit_log import AuditLog, RealAuditLogWriteBlocked
from agent_core.portal import MODULE_AWARDED
from agent_core.portal.config import DATA_DIR, DEFAULT_PATHS, PortalPaths
from agent_core.portal.store import PortalStore

REAL_LOG = DATA_DIR / "audit_log" / "audit_log.jsonl"

# Never a real person. The leaked entries were attributable to a real
# member of staff only because a reproduction passed that string.
TEST_ACTOR = "test_qa (md) - QA"


def _same_resolved(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def _real_log_fingerprint() -> tuple[int, str]:
    """(size, sha256) of the real log, or (-1, "") if it does not exist.
    Read-only; this is the evidence that nothing here wrote to it."""
    if not REAL_LOG.exists():
        return (-1, "")
    data = REAL_LOG.read_bytes()
    return (len(data), hashlib.sha256(data).hexdigest())


class _RealLogUntouched(unittest.TestCase):
    """Every subclass proves the real log did not change under it."""

    def setUp(self):
        self._before = _real_log_fingerprint()
        self.addCleanup(self._assert_real_log_untouched)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.paths = PortalPaths.under(self.root)
        self.paths.quote_log.parent.mkdir(parents=True, exist_ok=True)
        for path in (self.paths.tenders, self.paths.awarded, self.paths.sales_invoices):
            path.write_text("[]", encoding="utf-8")

    def _assert_real_log_untouched(self):
        self.assertEqual(
            _real_log_fingerprint(),
            self._before,
            "the real audit log changed during this test — that is the leak this suite exists to prevent",
        )

    # -- helpers ---------------------------------------------------------
    def stand_in_for_the_real_log(self) -> Path:
        """Make a tmpdir be what the guard considers the real log, for the
        duration of one test. See the module docstring: a refusal test's
        failure mode is a real write, so the thing it is refused from must
        not be the real file."""
        pretend = self.root / "pretend_real_audit_log"
        patcher = patch.object(audit_log_module, "REAL_LOG_DIR", pretend)
        patcher.start()
        self.addCleanup(patcher.stop)
        return pretend

    def pretend_real_log(self) -> AuditLog:
        return AuditLog(log_dir=audit_log_module.REAL_LOG_DIR)

    def use_the_pretend_real_singleton(self) -> None:
        """Undo conftest's autouse isolation, pointing the process-wide
        log at the stand-in rather than the genuine one — so the guard
        itself is what is measured, not the fixture."""
        saved = audit_log_module._LOG
        audit_log_module._LOG = AuditLog(log_dir=audit_log_module.REAL_LOG_DIR)
        self.addCleanup(lambda: setattr(audit_log_module, "_LOG", saved))

    def isolated_store(self) -> PortalStore:
        return PortalStore.for_paths(self.paths, module=MODULE_AWARDED, key_field="offer_no", label="Awarded entry")

    def tmp_log_entries(self) -> list[dict]:
        return self._entries_at(self.paths.audit_log_dir / "audit_log.jsonl")

    @staticmethod
    def _entries_at(path: Path) -> list[dict]:
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# Defence 1 — the log travels with the paths
# ---------------------------------------------------------------------------
class TestPortalPathsCarriesTheAuditLog(_RealLogUntouched):
    def test_under_a_tmpdir_puts_the_audit_log_in_the_tmpdir(self):
        self.assertEqual(self.paths.audit_log_dir, self.root / "audit_log")

    def test_the_default_paths_still_point_at_the_real_log(self):
        self.assertEqual(DEFAULT_PATHS.audit_log_dir, DATA_DIR / "audit_log")

    def test_the_real_log_dir_constant_is_the_real_path(self):
        # Write-free, and the reason the stand-in above is safe: if this
        # constant named the wrong directory, every refusal test would be
        # guarding something that is not the live log.
        self.assertEqual(audit_log_module.REAL_LOG_DIR, DATA_DIR / "audit_log")

    def test_a_tmpdir_paths_knows_it_is_isolated(self):
        self.assertTrue(self.paths.is_isolated())

    def test_the_real_paths_know_they_are_not(self):
        self.assertFalse(DEFAULT_PATHS.is_isolated())

    def test_for_paths_wires_both_halves_from_one_object(self):
        store = self.isolated_store()
        self.assertEqual(Path(store._path), self.paths.awarded)
        self.assertEqual(store._audit_log_dir, self.paths.audit_log_dir)

    def test_for_paths_maps_every_module_to_its_own_file(self):
        from agent_core.portal import MODULE_QUOTATION, MODULE_SALES, MODULE_TENDER

        expected = {
            MODULE_QUOTATION: self.paths.quote_log,
            MODULE_TENDER: self.paths.tenders,
            MODULE_AWARDED: self.paths.awarded,
            MODULE_SALES: self.paths.sales_invoices,
        }
        for module, path in expected.items():
            store = PortalStore.for_paths(self.paths, module=module, key_field="k", label="K")
            self.assertEqual(Path(store._path), path, module)


class TestAnIsolatedWriteIsAuditedIntoTheTmpdir(_RealLogUntouched):
    """The leak's replacement behaviour: a test's audit entry still gets
    written — just somewhere the test owns, where it can be asserted on."""

    def setUp(self):
        super().setUp()
        self.stand_in_for_the_real_log()
        self.use_the_pretend_real_singleton()  # a "real" log is live; the guard must still hold
        self.store = self.isolated_store()
        self.store.create(
            {"offer_no": "TEST-AUD-001", "awarded_value": 1000, "status": "Awarded"},
            role="desk2",
            actor=TEST_ACTOR,
        )

    def test_the_entry_landed_in_the_temporary_log(self):
        entries = self.tmp_log_entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["action"], "awarded.created")
        self.assertEqual(entries[0]["details"]["item_id"], "TEST-AUD-001")

    def test_nothing_reached_the_process_wide_log(self):
        self.assertEqual(self._entries_at(audit_log_module.REAL_LOG_DIR / "audit_log.jsonl"), [])

    def test_the_actor_is_recorded_so_a_test_can_assert_on_it(self):
        # The point of writing it rather than suppressing it: the leaked
        # entries were only noticed because of the actor string.
        self.assertEqual(self.tmp_log_entries()[0]["actor"], TEST_ACTOR)

    def test_the_temporary_log_is_a_real_chain_starting_from_genesis(self):
        log = AuditLog(log_dir=self.paths.audit_log_dir)
        self.assertTrue(log.verify_chain()["valid"])
        self.assertEqual(self.tmp_log_entries()[0]["seq"], 0)

    def test_an_edit_is_audited_there_too(self):
        self.store.update("TEST-AUD-001", {"awarded_value": 2000}, role="desk2", actor=TEST_ACTOR)
        actions = [e["action"] for e in self.tmp_log_entries()]
        self.assertEqual(actions, ["awarded.created", "awarded.updated"])


# ---------------------------------------------------------------------------
# Defence 2 — the real log refuses the write
# ---------------------------------------------------------------------------
class TestTheRealLogRefusesAPytestWrite(_RealLogUntouched):
    def setUp(self):
        super().setUp()
        self.pretend = self.stand_in_for_the_real_log()

    def _assert_nothing_was_written(self):
        self.assertEqual(self._entries_at(self.pretend / "audit_log.jsonl"), [])

    def test_appending_to_the_real_log_raises(self):
        with self.assertRaises(RealAuditLogWriteBlocked):
            self.pretend_real_log().append(actor=TEST_ACTOR, action="awarded.created", details={"item_id": "TEST-X"})
        self._assert_nothing_was_written()

    def test_a_refusal_does_not_even_create_the_directory(self):
        # The refusal happens before mkdir and before the lock, so a
        # blocked write leaves the filesystem exactly as it was.
        with self.assertRaises(RealAuditLogWriteBlocked):
            self.pretend_real_log().append(actor=TEST_ACTOR, action="awarded.created")
        self.assertFalse(self.pretend.exists())

    def test_the_message_says_how_to_isolate_instead(self):
        with self.assertRaises(RealAuditLogWriteBlocked) as caught:
            self.pretend_real_log().append(actor=TEST_ACTOR, action="awarded.created")
        self.assertIn("PortalPaths.under(tmp)", str(caught.exception))

    def test_record_decision_is_refused_too(self):
        # The exact call PortalStore._audit() used to make.
        self.use_the_pretend_real_singleton()
        with self.assertRaises(RealAuditLogWriteBlocked):
            audit_log_module.record_decision("awarded", "TEST-X", "created", TEST_ACTOR)
        self._assert_nothing_was_written()

    def test_reading_the_genuine_log_is_never_blocked(self):
        # Verifying the real chain from a test is safe and useful; only
        # writing a test artefact into it is not. Deliberately the
        # GENUINE path, because reading it is harmless.
        with patch.object(audit_log_module, "REAL_LOG_DIR", DATA_DIR / "audit_log"):
            genuine = AuditLog()
            self.assertIn("valid", genuine.verify_chain())
            self.assertIsInstance(genuine.list_all(limit=1), list)

    def test_a_temporary_log_is_not_blocked(self):
        entry = AuditLog(log_dir=self.root / "elsewhere").append(actor=TEST_ACTOR, action="b.c")
        self.assertEqual(entry["seq"], 0)

    def test_the_override_is_available_but_off_by_default(self):
        self.assertNotEqual(os.environ.get(audit_log_module.ALLOW_REAL_WRITE_ENV), "1")
        self.assertIsNotNone(self.pretend_real_log()._blocked_reason())

    def test_the_override_lifts_the_block(self):
        with patch.dict(os.environ, {audit_log_module.ALLOW_REAL_WRITE_ENV: "1"}):
            self.assertIsNone(self.pretend_real_log()._blocked_reason())

    def test_the_genuine_path_is_refused_even_with_real_log_dir_pointed_elsewhere(self):
        """The hole the ten leaked entries went through, closed.

        REAL_LOG_DIR is a stand-in for this whole class, so by the
        configurable check alone the GENUINE data/audit_log would look
        like an ordinary directory and be written. _hard_real_log_dir()
        recomputes the genuine path from __file__ and is consulted
        separately, so it is refused anyway.

        ASSERTS ON THE REFUSAL REASON, NOT BY CALLING append().
        _blocked_reason() is a pure read and is the exact value append()
        consults before doing anything, so this covers the same decision
        with no code path here that can write. An earlier version did
        call append() on the genuine path and relied on the guard to stop
        it — write-free while passing, but a real write the moment it did
        not, which is how seq 486-495 happened. CLAUDE.md now forbids
        running anything merely capable of writing to the real data/
        directory, and that includes this test's own failure mode.

        That append() really consults this is covered by the stand-in
        cases above, which exercise the whole call on a tmpdir.
        """
        self.assertFalse(
            _same_resolved(audit_log_module.REAL_LOG_DIR, DATA_DIR / "audit_log"),
            "this test is meaningless unless REAL_LOG_DIR is standing somewhere else",
        )
        reason = AuditLog(log_dir=DATA_DIR / "audit_log")._blocked_reason()
        self.assertIsNotNone(reason, "the genuine log must be refused even when REAL_LOG_DIR points away")
        self.assertIn("independent of REAL_LOG_DIR", reason)

    def test_the_hard_path_is_computed_not_configured(self):
        # Write-free. If this ever stops naming data/audit_log, the
        # backstop above is guarding the wrong directory.
        self.assertEqual(audit_log_module._hard_real_log_dir(), DATA_DIR / "audit_log")

    def test_is_the_real_log_distinguishes_the_two(self):
        self.assertTrue(self.pretend_real_log().is_the_real_log())
        self.assertFalse(AuditLog(log_dir=self.root / "elsewhere").is_the_real_log())


class TestABarePathStoreCannotReachTheRealLog(_RealLogUntouched):
    """The original leak, reproduced: a store built from a tmp path with
    no audit directory, while the process-wide log is the real one. This
    is what the reproduction script did."""

    def setUp(self):
        super().setUp()
        self.pretend = self.stand_in_for_the_real_log()
        self.use_the_pretend_real_singleton()

    def test_a_create_is_refused_rather_than_leaked(self):
        store = PortalStore(str(self.paths.awarded), module=MODULE_AWARDED, key_field="offer_no", label="Awarded entry")
        with self.assertRaises(RealAuditLogWriteBlocked):
            store.create({"offer_no": "TEST-LEAK-001", "awarded_value": 1}, role="desk2", actor=TEST_ACTOR)
        self.assertEqual(self._entries_at(self.pretend / "audit_log.jsonl"), [])

    def test_for_paths_is_the_fix_the_message_points_at(self):
        store = self.isolated_store()
        store.create({"offer_no": "TEST-LEAK-002", "awarded_value": 1}, role="desk2", actor=TEST_ACTOR)
        self.assertEqual(len(self.tmp_log_entries()), 1)
        self.assertEqual(self._entries_at(self.pretend / "audit_log.jsonl"), [])

    def test_the_real_app_is_unaffected(self):
        # DEFAULT_PATHS is not isolated, so nothing here refuses it. Built,
        # not written to — a real create is exactly what must not happen.
        store = PortalStore.for_paths(DEFAULT_PATHS, module=MODULE_AWARDED, key_field="offer_no", label="Awarded entry")
        self.assertFalse(store._writes_to_an_isolated_store())


if __name__ == "__main__":
    unittest.main()
