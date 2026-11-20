"""JARVIS Accuracy-First Upgrade — Phase 6 benchmark structural integrity.

This test file validates the STRUCTURE of the 1,000+ question benchmark
(every record is schema-valid, counts match the governing directive,
IDs are globally unique, every referenced tool is real) — it does NOT
run the benchmark against JARVIS itself (that is a separate, not-yet-
built, explicitly opt-in, read-only evaluation runner; see README.md).

Nothing here reads, writes, or modifies any file under data/, any
database, or any Kill Switch state — every file under this directory is
a plain Python module containing only list-of-dict literals.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

BENCHMARK_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCHMARK_DIR.parents[1]
for _p in (str(REPO_ROOT), str(BENCHMARK_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import schema  # noqa: E402
import questions_forecasting_decision_support as fds  # noqa: E402
import questions_inventory as inv  # noqa: E402
import questions_multistep_followup_safety as mfs  # noqa: E402
import questions_purchasing_suppliers_operations as pur  # noqa: E402
import questions_reconciliation_anomaly as rec  # noqa: E402
import questions_sales_finance_receivables as sfr  # noqa: E402

CATEGORY_MODULES = {
    "inventory": inv.QUESTIONS,
    "sales_finance_receivables": sfr.QUESTIONS,
    "forecasting_decision_support": fds.QUESTIONS,
    "reconciliation_anomaly": rec.QUESTIONS,
    "purchasing_suppliers_operations": pur.QUESTIONS,
    "multistep_followup_ambiguity_safety": mfs.QUESTIONS,
}


class TestPerCategoryCounts(unittest.TestCase):
    def test_every_category_has_its_directive_mandated_count(self):
        for category, required in schema.CATEGORY_REQUIRED_COUNTS.items():
            with self.subTest(category=category):
                self.assertEqual(len(CATEGORY_MODULES[category]), required)

    def test_total_is_at_least_one_thousand(self):
        total = sum(len(qs) for qs in CATEGORY_MODULES.values())
        self.assertGreaterEqual(total, 1000)
        self.assertEqual(total, sum(schema.CATEGORY_REQUIRED_COUNTS.values()))


class TestEveryRecordIsSchemaValid(unittest.TestCase):
    def test_no_record_in_any_category_fails_validate_question(self):
        failures = []
        for category, qs in CATEGORY_MODULES.items():
            for q in qs:
                problems = schema.validate_question(q)
                if problems:
                    failures.append((category, q.get("id", "<no id>"), problems))
        self.assertEqual(failures, [])

    def test_every_record_declares_the_category_its_own_file_is_for(self):
        mismatches = []
        for category, qs in CATEGORY_MODULES.items():
            for q in qs:
                if q["category"] != category:
                    mismatches.append((category, q.get("id"), q["category"]))
        self.assertEqual(mismatches, [])


class TestGlobalIdUniqueness(unittest.TestCase):
    def test_ids_are_unique_across_the_entire_benchmark_not_just_one_file(self):
        all_ids = [q["id"] for qs in CATEGORY_MODULES.values() for q in qs]
        duplicates = {i for i in all_ids if all_ids.count(i) > 1}
        self.assertEqual(duplicates, set())

    def test_every_id_uses_its_category_prefix(self):
        bad = []
        for category, qs in CATEGORY_MODULES.items():
            prefix = schema.ID_PREFIX_BY_CATEGORY[category]
            for q in qs:
                if not q["id"].startswith(prefix + "-"):
                    bad.append((category, q["id"]))
        self.assertEqual(bad, [])


class TestOnlyRealToolsAreReferenced(unittest.TestCase):
    def test_every_expected_tool_path_entry_is_a_real_registered_tool(self):
        bad = []
        for category, qs in CATEGORY_MODULES.items():
            for q in qs:
                for tool in q["expected_tool_path"]:
                    if tool not in schema.REAL_TOOL_NAMES:
                        bad.append((category, q["id"], tool))
        self.assertEqual(bad, [])

    def test_schemas_tool_role_map_still_matches_the_real_live_registry(self):
        # Defense in depth: schema.py keeps its OWN copy of the real
        # tool->roles map (see its module docstring) so category files
        # can be authored without importing agent_core at generation
        # time. This test is the one place that copy is checked against
        # the actual, currently-registered source of truth — if a future
        # phase changes RBAC, this fails until schema.py is updated,
        # rather than letting the benchmark silently drift from reality.
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS

        live = {name: set(roles) for name, roles in TOOL_ROLE_REQUIREMENTS.items()}
        recorded = {name: set(roles) for name, roles in schema.REAL_TOOL_ROLES.items()}
        self.assertEqual(recorded, live)

    def test_a_question_never_expects_a_tool_call_the_askers_role_is_not_allowed(self):
        # A question whose expected_result_type is "unauthorized" is
        # explicitly testing a denial, and may legitimately pair that
        # role with a tool it's NOT allowed to call (that's the point).
        # Every other question's expected_tool_path must only use tools
        # the stated role is actually permitted to call, or the record
        # is secretly asserting an impossible golden path.
        bad = []
        for category, qs in CATEGORY_MODULES.items():
            for q in qs:
                if q["expected_result_type"] == "unauthorized":
                    continue
                for tool in q["expected_tool_path"]:
                    allowed_roles = schema.REAL_TOOL_ROLES.get(tool, set())
                    if q["role"] not in allowed_roles:
                        bad.append((category, q["id"], q["role"], tool))
        self.assertEqual(bad, [])


class TestSyntheticDataLabeling(unittest.TestCase):
    def test_no_category_file_imports_real_data_access_libraries(self):
        # These are plain data files (lists of dicts) — none of them
        # should ACTUALLY IMPORT pandas/openpyxl/sqlite3 or any project
        # data loader module. A future accidental "helper" that reads
        # real files into this benchmark would defeat its
        # synthetic-fixture purpose. This checks real import statements
        # only — a question's own required_source_data/support_notes
        # string is expected and allowed to CITE a real file path like
        # "utils/stock_loader.py" by name as evidence, which is not an
        # import and must not trip this guard.
        import re

        import_pattern = re.compile(
            r"^\s*(import\s+(pandas|sqlite3|openpyxl|smart_accounts)\b"
            r"|from\s+(pandas|sqlite3|openpyxl|smart_accounts|utils\.stock_loader|utils\.outstanding_loader)\s+import)",
            re.MULTILINE,
        )
        for mod_file in (inv.__file__, sfr.__file__, fds.__file__, rec.__file__, pur.__file__, mfs.__file__):
            text = Path(mod_file).read_text(encoding="utf-8")
            match = import_pattern.search(text)
            self.assertIsNone(match, f"{mod_file} contains a real import: {match.group(0) if match else ''}")


if __name__ == "__main__":
    unittest.main()
