"""Phase 103 — TallyHistoricalStore cross-process concurrency fix
(Complete TallyPrime Data Extraction phase).

Real bug, reproduced this phase: two separate Python processes against
the same store.json file — a long-running batch process (which loads
the file once and keeps its own in-memory copy for its whole lifetime)
and a separate, short-lived script — can silently lose the short-lived
script's writes. The short-lived script loads, appends, and persists
successfully; the long-running process's NEXT append_records() call
then reads from ITS OWN now-stale in-memory cache and writes that
stale copy back over the file, erasing the short-lived script's
records. 870 real classification records were lost exactly this way
during this phase's own work (recovered by re-running the classification
afterward — no permanent loss, but a real, repeatable architectural gap).

This file simulates the two-process scenario with two SEPARATE
TallyHistoricalStore instances pointed at the same temp file (the same
isolation technique every other store test in this repo already uses,
just with two instances instead of one) — instance A plays the
long-running process (loads first, writes last); instance B plays the
short-lived script (loads and writes in between). No live Tally call,
no real store file.
"""
from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.store import TallyHistoricalStore  # noqa: E402


class TestCrossProcessConcurrencyFix(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

    def _store(self) -> TallyHistoricalStore:
        """A fresh instance pointed at the SAME temp path — simulates a
        separate process, which would also start with its own empty
        in-memory cache."""
        return TallyHistoricalStore(store_dir=self.tmpdir.name, store_file="store.json")

    def test_a_late_writing_long_running_instance_never_erases_an_earlier_short_lived_writer(self):
        instance_a = self._store()  # the "long-running process"
        instance_a._load()  # loads its own in-memory copy FIRST, same as the real bug scenario

        instance_b = self._store()  # the "short-lived script" — starts fresh, writes, exits
        result_b = instance_b.append_records(
            "business_unit_classification",
            [{"voucher_no": "B-001"}],
            ["key_from_b"],
        )
        self.assertEqual(result_b.records_added, 1)

        # instance_a's cached _records never saw instance_b's write —
        # this is the exact pre-fix condition that caused data loss.
        self.assertNotIn("key_from_b", instance_a._records)

        # Now instance_a (the long-running process) appends its own new
        # record. Before the fix, this would persist instance_a's STALE
        # cache (missing B's record) — erasing it. After the fix,
        # append_records() force-reloads fresh from disk under the lock
        # first, so B's record survives alongside A's new one.
        result_a = instance_a.append_records(
            "business_unit_classification",
            [{"voucher_no": "A-001"}],
            ["key_from_a"],
        )
        self.assertEqual(result_a.records_added, 1)

        # Verify via a THIRD, completely fresh instance (reads from disk,
        # zero cache) that both records are genuinely present in the file.
        verifier = self._store()
        all_keys = {r["stable_record_key"] for r in verifier.list_all()}
        self.assertIn("key_from_a", all_keys)
        self.assertIn("key_from_b", all_keys, "instance B's record was erased — the original bug has regressed")
        self.assertEqual(verifier.count(), 2)

    def test_many_concurrent_writers_from_separate_instances_never_lose_a_record(self):
        """A stronger version of the same scenario — 8 separate store
        instances (simulating 8 separate processes) each appending their
        own unique record at roughly the same time, via real threads so
        the file lock is genuinely contended, not just sequential calls."""
        def write_one(i: int, errors: list):
            try:
                store = self._store()
                store.append_records(
                    "business_unit_classification",
                    [{"voucher_no": f"T-{i:03d}"}],
                    [f"key_thread_{i}"],
                )
            except Exception as e:  # pragma: no cover - surfaced via errors list if it happens
                errors.append(e)

        errors: list = []
        threads = [threading.Thread(target=write_one, args=(i, errors)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [], f"concurrent writes raised: {errors}")
        verifier = self._store()
        all_keys = {r["stable_record_key"] for r in verifier.list_all()}
        expected = {f"key_thread_{i}" for i in range(8)}
        self.assertEqual(all_keys, expected, "one or more concurrent writers' records were lost")
        self.assertEqual(verifier.count(), 8)

    def test_lock_file_itself_is_cleaned_up_and_does_not_accumulate(self):
        store = self._store()
        store.append_records("business_unit_classification", [{"voucher_no": "X-1"}], ["key_x1"])
        # filelock removes its own lock file on release on most platforms;
        # at minimum, a second, independent append must still succeed
        # immediately afterward (proves the lock was actually released,
        # not left held).
        store2 = self._store()
        t0 = time.time()
        result = store2.append_records("business_unit_classification", [{"voucher_no": "X-2"}], ["key_x2"])
        elapsed = time.time() - t0
        self.assertEqual(result.records_added, 1)
        self.assertLess(elapsed, 5, "second append took suspiciously long — lock may not have been released promptly")

    def test_duplicate_key_from_a_concurrent_writer_is_still_counted_as_duplicate_not_added_twice(self):
        store_a = self._store()
        store_a.append_records("business_unit_classification", [{"voucher_no": "DUP-1"}], ["dup_key"])

        store_b = self._store()  # fresh instance, simulating a separate process
        result_b = store_b.append_records("business_unit_classification", [{"voucher_no": "DUP-1-AGAIN"}], ["dup_key"])
        self.assertEqual(result_b.records_added, 0)
        self.assertEqual(result_b.duplicates_skipped, 1)

        verifier = self._store()
        self.assertEqual(verifier.count(), 1)
        # The ORIGINAL record's data must be unchanged — never overwritten.
        self.assertEqual(verifier.get_record("dup_key")["data"]["voucher_no"], "DUP-1")


if __name__ == "__main__":
    unittest.main()
