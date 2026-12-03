"""Direct unit tests for agent_core/portal/atomic_io.py — the lock +
atomic-write primitive behind the 2026-12-03 race-condition fix (see
tests/test_quotation_concurrency.py and
tests/test_portal_store_concurrency.py for the end-to-end versions)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.portal.atomic_io import atomic_write_json, lock_for  # noqa: E402


class TestLockFor(unittest.TestCase):
    def test_the_same_path_always_returns_the_same_lock_object(self):
        self.assertIs(lock_for("C:/some/path.json"), lock_for("C:/some/path.json"))

    def test_different_paths_get_different_locks(self):
        self.assertIsNot(lock_for("C:/some/path.json"), lock_for("C:/some/other.json"))

    def test_case_and_relative_path_differences_still_resolve_to_the_same_lock(self):
        """Windows paths are case-insensitive — two callers spelling the
        same file differently must still serialize against each other,
        or the lock protects nothing."""
        with tempfile.TemporaryDirectory() as tmp:
            p1 = os.path.join(tmp, "Data.JSON")
            p2 = os.path.join(tmp, "data.json")
            self.assertIs(lock_for(p1), lock_for(p2))

    def test_it_is_a_real_mutex(self):
        lock = lock_for("C:/yet/another/path.json")
        acquired = lock.acquire(blocking=False)
        self.assertTrue(acquired)
        try:
            self.assertFalse(lock.acquire(blocking=False))
        finally:
            lock.release()


class TestAtomicWriteJson(unittest.TestCase):
    def test_writes_readable_json_and_creates_missing_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "nested", "store.json")
            atomic_write_json(path, [{"a": 1}, {"b": 2}])
            self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8")), [{"a": 1}, {"b": 2}])

    def test_overwrites_existing_content_completely(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "store.json")
            atomic_write_json(path, [{"a": 1}])
            atomic_write_json(path, [{"b": 2}])
            self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8")), [{"b": 2}])

    def test_leaves_no_temp_file_behind_on_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "store.json")
            atomic_write_json(path, [{"a": 1}])
            leftovers = [f for f in os.listdir(tmp) if f != "store.json"]
            self.assertEqual(leftovers, [])

    def test_a_failure_mid_serialization_leaves_the_original_file_untouched(self):
        """An object json can't serialize (here, a set) must raise — and
        the pre-existing file must survive exactly as it was, never left
        half-written or truncated."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "store.json")
            atomic_write_json(path, [{"a": 1}])
            before = Path(path).read_text(encoding="utf-8")

            class Unserializable:
                def __repr__(self):
                    raise TypeError("deliberately unrepresentable")

            with self.assertRaises(TypeError):
                atomic_write_json(path, [Unserializable()])

            self.assertEqual(Path(path).read_text(encoding="utf-8"), before)
            leftovers = [f for f in os.listdir(tmp) if f != "store.json"]
            self.assertEqual(leftovers, [], "a failed write left its temp file behind")


if __name__ == "__main__":
    unittest.main()
