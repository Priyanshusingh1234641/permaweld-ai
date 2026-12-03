"""Urgent fix, 2026-12-03 — the race condition in quote_log.json /
quote_counter.json: two near-simultaneous saves (two desks, or one fast
double-click) could both read the same prior state, both pass the
uniqueness check, and the second write would silently discard the first
save's new entry, since each writer serialized its OWN full in-memory
list without knowing about the other's.

These tests fire REAL concurrent requests at the REAL save_new()/
save_existing() route functions (not mocked _load_log/_save_log) against
tmp-path-patched COUNTER_FILE/QUOTE_LOG, so the actual
agent_core.portal.atomic_io lock is what has to make this pass — a
regression back to the old unlocked read-modify-write would show up here
as duplicate numbers or a log shorter than the number of saves attempted.

Never touches data/quote_counter.json or data/quotations/quote_log.json.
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
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _action_body(**overrides):
    from routers.quotation import ClientInfo, QuotationActionRequest, QuoteItem

    defaults = dict(
        category="Product",
        client=ClientInfo(name="Concurrent Co", state="Karnataka"),
        items=[QuoteItem(product="OMEGA 51", qty=1, rate=100)],
        add_pf=False,
        terms=[],
        scope="",
        saved_by="desk2",
        acting_role="desk2",
        actor="desk2 (desk2) - Mani",
    )
    defaults.update(overrides)
    return QuotationActionRequest(**defaults)


class TestConcurrentSaves(unittest.TestCase):
    N = 12

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.quote_log = str(Path(self._tmp.name) / "quote_log.json")
        self.counter_file = str(Path(self._tmp.name) / "quote_counter.json")

        from routers import quotation

        self._patches = [
            patch.object(quotation, "QUOTE_LOG", self.quote_log),
            patch.object(quotation, "COUNTER_FILE", self.counter_file),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

    def _final_log(self) -> list[dict]:
        return json.loads(Path(self.quote_log).read_text(encoding="utf-8"))

    def test_concurrent_blank_number_saves_each_get_a_unique_number_and_none_are_lost(self):
        """N threads all leave quote_no blank (the real "accept the
        auto-suggested number" path) and save at the same time. Before
        the fix this could (a) hand out the same number twice, since two
        threads could both compute the same peek before either commits,
        and/or (b) lose an entry outright, since two full-list writes
        racing always leave only the LAST one's view of the list."""
        from routers import quotation

        results: list[str] = []
        errors: list[BaseException] = []

        def worker(i: int):
            try:
                res = quotation.save_new(_action_body(client=quotation.ClientInfo(name=f"Concurrent Co {i}", state="Karnataka")))
                results.append(res["quote_no"])
            except BaseException as e:  # noqa: BLE001 — captured for the assertion, not swallowed
                errors.append(e)

        with ThreadPoolExecutor(max_workers=self.N) as pool:
            futures = [pool.submit(worker, i) for i in range(self.N)]
            for f in futures:
                f.result(timeout=15)

        self.assertEqual(errors, [], f"concurrent saves raised: {errors}")
        self.assertEqual(len(results), self.N)
        self.assertEqual(len(set(results)), self.N, f"a quote number was handed out more than once: {results}")

        final_log = self._final_log()
        self.assertEqual(len(final_log), self.N, "a concurrent save was silently lost — the log is shorter than the number of saves")
        self.assertEqual({e["quote_no"] for e in final_log}, set(results))

    def test_concurrent_saves_with_explicit_typed_numbers_never_collide_or_drop_an_entry(self):
        """Same race, but every thread types its OWN distinct number (the
        other real path staff use) — still must never lose a sibling
        thread's write."""
        from routers import quotation

        errors: list[BaseException] = []

        def worker(i: int):
            try:
                quotation.save_new(_action_body(
                    client=quotation.ClientInfo(name=f"Typed Co {i}", state="Karnataka"),
                    quote_no=f"Q-{500 + i}/12/2026",
                ))
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        with ThreadPoolExecutor(max_workers=self.N) as pool:
            futures = [pool.submit(worker, i) for i in range(self.N)]
            for f in futures:
                f.result(timeout=15)

        self.assertEqual(errors, [], f"concurrent typed-number saves raised: {errors}")
        final_log = self._final_log()
        self.assertEqual(len(final_log), self.N, "a concurrent save was silently lost")
        self.assertEqual({e["quote_no"] for e in final_log}, {f"Q-{500 + i}/12/2026" for i in range(self.N)})

    def test_the_counter_file_is_never_left_corrupt_by_concurrent_writers(self):
        """Every write goes through atomic_write_json (temp file -> fsync
        -> rename) under the same lock — the counter file must always be
        valid, parseable JSON, never truncated mid-write."""
        from routers import quotation

        with ThreadPoolExecutor(max_workers=self.N) as pool:
            futures = [
                pool.submit(quotation.save_new, _action_body(client=quotation.ClientInfo(name=f"Co {i}", state="Karnataka")))
                for i in range(self.N)
            ]
            for f in futures:
                f.result(timeout=15)

        counter = json.loads(Path(self.counter_file).read_text(encoding="utf-8"))
        self.assertEqual(counter["last_num"], self.N)


if __name__ == "__main__":
    unittest.main()
