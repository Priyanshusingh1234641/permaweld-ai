"""Phase 68 — Final Production Readiness & Security Audit.

Covers the second fix made during this audit (S2 from
PRODUCTION_READINESS_AUDIT.md): utils/pdf_generator.py's
generate_client_report()/generate_monthly_report() built a filename
directly from a caller-supplied string (reachable from an authenticated
HTTP request path, fastapi_service/routers/reports.py's
GET /client/{client_name}) with only a space->underscore replace — no
path-separator/traversal check. On Windows, os.path.join() discards its
first argument entirely if the second looks like an absolute path, so an
unsanitized component could make the generated report write anywhere on
disk. This tests the new _safe_filename_component() sanitizer directly —
no real PDF is generated, no real business data file is read, nothing is
written to the real outputs/ directory.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestSafeFilenameComponent(unittest.TestCase):
    def setUp(self):
        from utils.pdf_generator import _safe_filename_component

        self.sanitize = _safe_filename_component

    def test_windows_absolute_path_traversal_is_neutralized(self):
        """The exact failure mode this fix closes: on Windows,
        os.path.join(OUTPUT_DIR, result) would otherwise discard
        OUTPUT_DIR entirely once this string looks like an absolute path."""
        malicious = r"C:\Windows\System32\evil"
        result = self.sanitize(malicious)
        self.assertNotIn(":", result)
        self.assertNotIn("\\", result)
        self.assertNotIn("/", result)

    def test_relative_traversal_sequence_is_neutralized(self):
        result = self.sanitize("../../../etc/passwd")
        self.assertNotIn("..", result)
        self.assertNotIn("/", result)

    def test_unc_path_is_neutralized(self):
        result = self.sanitize(r"\\attacker-host\share\file")
        self.assertNotIn("\\", result)

    def test_result_never_contains_a_path_separator_for_any_input(self):
        for payload in ["a/b", "a\\b", "a:b", "a*b", "a?b", 'a"b', "a<b>c", "a|b"]:
            result = self.sanitize(payload)
            self.assertTrue(all(c not in result for c in "/\\:*?\"<>|"), f"unsafe char survived for input {payload!r}: {result!r}")

    def test_ordinary_client_name_is_preserved_sensibly(self):
        """No behavior change for the real, legitimate case — same
        space-to-underscore substitution the original code already did."""
        result = self.sanitize("Acme Corp")
        self.assertEqual(result, "Acme_Corp")

    def test_empty_or_none_input_produces_a_safe_fallback_not_a_crash(self):
        self.assertEqual(self.sanitize(""), "unknown")
        self.assertEqual(self.sanitize(None), "unknown")

    def test_result_is_bounded_in_length(self):
        result = self.sanitize("A" * 500)
        self.assertLessEqual(len(result), 30)

    def test_client_report_filename_construction_stays_inside_output_dir(self):
        """End-to-end of just the filename-building logic (no PDF actually
        generated): os.path.join with the sanitized component can never
        escape OUTPUT_DIR, unlike the pre-fix raw client_name."""
        import os

        from utils.pdf_generator import OUTPUT_DIR, _safe_filename_component

        malicious_client_name = r"C:\Windows\System32\evil"
        safe = _safe_filename_component(malicious_client_name)
        filepath = os.path.join(OUTPUT_DIR, f"Permaweld_Client_{safe}_20261005.pdf")
        self.assertTrue(os.path.normpath(filepath).startswith(os.path.normpath(OUTPUT_DIR)))


if __name__ == "__main__":
    unittest.main()
