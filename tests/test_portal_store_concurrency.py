"""Urgent fix, 2026-12-03 — same race as quote_log.json/quote_counter.json
(see tests/test_quotation_concurrency.py), fixed for PortalStore
(tenders.json, awarded.json, sales_invoices.json) the same way: the whole
read-check-write cycle of every write method is now held under
agent_core.portal.atomic_io.lock_for(path).

Fires real concurrent threads at the real PortalStore.create()/update() —
not mocked I/O — against a tmp-path store, so a regression back to the
old unlocked version would show up here as a duplicate key slipping past
the uniqueness check or a sibling thread's record silently disappearing.

Never touches data/tenders.json, data/awarded.json or data/sales_invoices.json.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.portal import MODULE_AWARDED, DuplicateKeyError, PortalStore  # noqa: E402


class TestConcurrentCreates(unittest.TestCase):
    N = 15

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = str(Path(self._tmp.name) / "records.json")
        self.store = PortalStore(self.path, module=MODULE_AWARDED, key_field="offer_no", label="Offer number")
        patcher = patch("agent_core.integrations.audit_log.record_decision")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _on_disk(self) -> list[dict]:
        if not Path(self.path).exists():
            return []
        return json.loads(Path(self.path).read_text(encoding="utf-8"))

    def test_concurrent_creates_with_the_same_key_exactly_one_wins(self):
        """Before the fix: two near-simultaneous creates for the SAME key
        could both pass the uniqueness check against the same stale
        snapshot, and the second write would silently replace the
        first's record with its own — a duplicate-key guard that didn't
        actually guard anything under real concurrency."""
        successes: list[dict] = []
        failures: list[BaseException] = []

        def worker(i: int):
            try:
                rec = self.store.create({"offer_no": "SAME-KEY"}, role="desk2", actor=f"thread-{i}")
                successes.append(rec)
            except DuplicateKeyError as e:
                failures.append(e)

        with ThreadPoolExecutor(max_workers=self.N) as pool:
            futures = [pool.submit(worker, i) for i in range(self.N)]
            for f in futures:
                f.result(timeout=15)

        self.assertEqual(len(successes), 1, f"more than one thread believed it created the record: {successes}")
        self.assertEqual(len(failures), self.N - 1)
        self.assertTrue(all(isinstance(e, DuplicateKeyError) for e in failures))

        on_disk = self._on_disk()
        self.assertEqual(len(on_disk), 1, "the store ended up with more (or fewer) than exactly one record")
        self.assertEqual(on_disk[0]["offer_no"], "SAME-KEY")

    def test_concurrent_creates_with_different_keys_all_succeed_and_none_are_lost(self):
        """The lost-update half of the same bug: concurrent writes to
        DIFFERENT keys could still clobber each other, since each thread
        reads-the-whole-list then writes-the-whole-list back."""
        errors: list[BaseException] = []

        def worker(i: int):
            try:
                self.store.create({"offer_no": f"OFFER-{i}"}, role="desk2", actor=f"thread-{i}")
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        with ThreadPoolExecutor(max_workers=self.N) as pool:
            futures = [pool.submit(worker, i) for i in range(self.N)]
            for f in futures:
                f.result(timeout=15)

        self.assertEqual(errors, [], f"concurrent creates on distinct keys raised: {errors}")
        on_disk = self._on_disk()
        self.assertEqual(len(on_disk), self.N, "a sibling thread's record was silently lost")
        self.assertEqual({r["offer_no"] for r in on_disk}, {f"OFFER-{i}" for i in range(self.N)})

    def test_concurrent_updates_to_different_existing_records_never_lose_one_anothers_change(self):
        for i in range(self.N):
            self.store.create({"offer_no": f"OFFER-{i}", "awarded_value": 0}, role="desk2", actor="seed")

        errors: list[BaseException] = []

        def worker(i: int):
            try:
                self.store.update(f"OFFER-{i}", {"awarded_value": 1000 + i}, role="desk2", actor=f"thread-{i}")
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        with ThreadPoolExecutor(max_workers=self.N) as pool:
            futures = [pool.submit(worker, i) for i in range(self.N)]
            for f in futures:
                f.result(timeout=15)

        self.assertEqual(errors, [], f"concurrent updates raised: {errors}")
        on_disk = {r["offer_no"]: r for r in self._on_disk()}
        self.assertEqual(len(on_disk), self.N)
        for i in range(self.N):
            self.assertEqual(on_disk[f"OFFER-{i}"]["awarded_value"], 1000 + i, f"OFFER-{i}'s update was lost or overwritten by a sibling thread")


if __name__ == "__main__":
    unittest.main()
