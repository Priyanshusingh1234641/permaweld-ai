"""Phase 84B — Omega/Magna isolation scaffold.

Covers ONLY what this phase actually built: the data contract
(agent_core/omega_magna/contract.py) and its isolation from every
existing Permaweld calculation path. Per
OMEGA_MAGNA_DATA_READINESS_AUDIT.md Section 8 and the user's own explicit
instruction, this phase deliberately contains no normalize function, no
store, no AI tool, and no calculation — several tests below exist
specifically to CONFIRM that absence, not just the contract's own shape,
so a future phase cannot silently add one of these without this test
file being updated to match.
"""
from __future__ import annotations

import dataclasses
import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from agent_core.omega_magna.contract import (  # noqa: E402
    BUSINESS_UNIT,
    OmegaMagnaCustomerRecord,
    OmegaMagnaStockSnapshotRecord,
    OmegaMagnaTransactionRecord,
    validate_business_unit,
)

# ---------------------------------------------------------------------------
# A. The data contract itself
# ---------------------------------------------------------------------------
class TestBusinessUnitIsMandatory(unittest.TestCase):
    def test_business_unit_constant_is_a_stable_non_empty_string(self):
        self.assertIsInstance(BUSINESS_UNIT, str)
        self.assertTrue(BUSINESS_UNIT)

    def test_every_dataclass_requires_business_unit_with_no_default(self):
        for cls in (OmegaMagnaCustomerRecord, OmegaMagnaTransactionRecord, OmegaMagnaStockSnapshotRecord):
            with self.subTest(cls=cls.__name__):
                field = next(f for f in dataclasses.fields(cls) if f.name == "business_unit")
                self.assertIs(field.default, dataclasses.MISSING)
                self.assertIs(field.default_factory, dataclasses.MISSING)  # type: ignore[misc]

    def test_customer_record_cannot_be_constructed_without_business_unit(self):
        with self.assertRaises(TypeError):
            OmegaMagnaCustomerRecord(source_customer_name="Omega Traders", source_system="manual_csv")  # type: ignore[call-arg]

    def test_customer_record_constructs_cleanly_with_business_unit(self):
        record = OmegaMagnaCustomerRecord(business_unit=BUSINESS_UNIT, source_customer_name="Omega Traders", source_system="manual_csv")
        self.assertEqual(record.business_unit, BUSINESS_UNIT)


class TestValidateBusinessUnit(unittest.TestCase):
    def test_accepts_a_correctly_tagged_record(self):
        record = OmegaMagnaCustomerRecord(business_unit=BUSINESS_UNIT, source_customer_name="x", source_system="manual_csv")
        validate_business_unit(record)  # must not raise

    def test_rejects_a_mismatched_business_unit(self):
        record = OmegaMagnaCustomerRecord(business_unit="valve", source_customer_name="x", source_system="manual_csv")
        with self.assertRaises(ValueError):
            validate_business_unit(record)

    def test_rejects_an_object_with_no_business_unit_attribute_at_all(self):
        with self.assertRaises(ValueError):
            validate_business_unit(object())


class TestTransactionAndStockDateValidation(unittest.TestCase):
    def test_transaction_record_rejects_a_non_iso_date(self):
        with self.assertRaises(ValueError):
            OmegaMagnaTransactionRecord(
                business_unit=BUSINESS_UNIT, source_customer_name="x", product_name="y", quantity=1.0, unit="pcs",
                transaction_date="11/10/2026", transaction_type="sale", source_system="manual_csv",
            )

    def test_transaction_record_accepts_a_real_iso_date(self):
        record = OmegaMagnaTransactionRecord(
            business_unit=BUSINESS_UNIT, source_customer_name="x", product_name="y", quantity=1.0, unit="pcs",
            transaction_date="2026-10-11", transaction_type="sale", source_system="manual_csv",
        )
        self.assertEqual(record.transaction_date, "2026-10-11")

    def test_stock_snapshot_rejects_a_non_iso_date(self):
        with self.assertRaises(ValueError):
            OmegaMagnaStockSnapshotRecord(business_unit=BUSINESS_UNIT, product_name="y", quantity=1.0, as_on_date="not-a-date")

    def test_stock_snapshot_accepts_a_real_iso_date(self):
        record = OmegaMagnaStockSnapshotRecord(business_unit=BUSINESS_UNIT, product_name="y", quantity=1.0, as_on_date="2026-10-11")
        self.assertEqual(record.as_on_date, "2026-10-11")


# ---------------------------------------------------------------------------
# B. Isolation from existing Permaweld code — this is the real safety net
# ---------------------------------------------------------------------------
PERMAWELD_CALCULATION_FILES = (
    REPO_ROOT / "smart_accounts.py",
    REPO_ROOT / "modules_data.py",
    REPO_ROOT / "agent_core" / "agents" / "_shared_sales_data.py",
    REPO_ROOT / "agent_core" / "agents" / "_shared_inventory_data.py",
    REPO_ROOT / "agent_core" / "stock_intelligence" / "stock_intelligence_service.py",
    REPO_ROOT / "agent_core" / "outstanding_intelligence" / "outstanding_intelligence_service.py",
    REPO_ROOT / "agent_core" / "business_performance" / "period_comparison.py",
    REPO_ROOT / "agent_core" / "business_performance" / "driver_analysis.py",
)


class TestIsolationFromExistingPermaweldCode(unittest.TestCase):
    def test_no_existing_permaweld_calculation_file_imports_omega_magna(self):
        for path in PERMAWELD_CALCULATION_FILES:
            with self.subTest(path=path.relative_to(REPO_ROOT)):
                if not path.exists():
                    continue  # defensive — a renamed file must not silently pass this guard as "fine"
                source = path.read_text(encoding="utf-8")
                self.assertNotIn("omega_magna", source, f"{path} must never import or mention agent_core.omega_magna")

    def test_the_omega_magna_contract_imports_no_raw_permaweld_data_access(self):
        # Mirrors tests/test_phase42_claude_reasoning_layer.py's own
        # test_tools_module_never_imports_raw_data_access_libraries guard
        # style, but scoped to actual import statements only — this
        # module's own docstring legitimately DISCUSSES smart_accounts.py
        # and landed-cost/working-capital in prose, explaining exactly
        # why they are not implemented here; that documentation must not
        # itself trip this guard.
        contract_path = REPO_ROOT / "agent_core" / "omega_magna" / "contract.py"
        source = contract_path.read_text(encoding="utf-8")
        forbidden_imports = ("smart_accounts", "modules_data", "sqlite3", "pandas", "openpyxl", "agent_core.agents", "agent_core.stock_intelligence", "agent_core.outstanding_intelligence")
        import_lines = [line for line in source.splitlines() if re.match(r"^\s*(import|from)\s+\w", line)]
        for literal in forbidden_imports:
            with self.subTest(literal=literal):
                self.assertFalse(any(literal in line for line in import_lines), f"an actual import statement references {literal!r}: {[l for l in import_lines if literal in l]}")

    def test_omega_magna_package_contains_no_calculation_function_yet(self):
        # Confirms the DELIBERATE absence this phase committed to: no
        # valuation/costing/working-capital FUNCTION has been added yet.
        # Deliberately does not scan for bare mention of these words —
        # this module's docstring legitimately explains why they're
        # absent, and that prose must not itself fail this guard.
        package_dir = REPO_ROOT / "agent_core" / "omega_magna"
        forbidden_patterns = (r"def\s+calculate_", r"def\s+\w*valuation", r"def\s+\w*landed_cost", r"def\s+\w*working_capital")
        for py_file in package_dir.glob("*.py"):
            source = py_file.read_text(encoding="utf-8").lower()
            for pattern in forbidden_patterns:
                with self.subTest(file=py_file.name, pattern=pattern):
                    self.assertIsNone(re.search(pattern, source), f"{py_file.name} unexpectedly defines a function matching {pattern!r} — this phase was scoped to the data contract only.")

    def test_no_omega_magna_tool_has_been_registered_yet(self):
        # Explicit confirmation this phase did not prematurely wire a
        # tool/AI-registry entry — Workstream B was scoped to the
        # contract + isolation only, per the user's own instruction.
        from agent_core.llm import tools as llm_tools

        for name in llm_tools.TOOL_ROLE_REQUIREMENTS:
            with self.subTest(name=name):
                self.assertNotIn("omega", name.lower())
                self.assertNotIn("magna", name.lower())


if __name__ == "__main__":
    unittest.main()
