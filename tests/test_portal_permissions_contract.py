"""The single-source-of-truth check for the FINAL ACCESS MATRIX.

Urgent fix, 2026-12-03: Bug 1 (Mani blocked from saving an invoice) and
Bug 2 (Lijo's sidebar "Awarded" link landing on /unavailable) were both
caused by two independently-edited role lists for the same feature
drifting apart — one in agent_core/portal/permissions.py, a different
one in next-app/lib/domain/roles.ts or an Express route file.

docs/permissions_matrix.json is the one plain-JSON mirror of the matrix
both backend and frontend are supposed to implement. This test checks
agent_core.portal.permissions against it; next-app/tests/
role-permissions-contract.test.ts checks the frontend side against the
SAME file. Whoever next edits the matrix in only one place — the exact
mistake that caused both bugs — gets a failing test instead of a live
incident.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.portal import can_read, can_write  # noqa: E402

CONTRACT_PATH = REPO_ROOT / "docs" / "permissions_matrix.json"


class TestPermissionsMatchTheContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

    def test_every_module_in_the_contract_is_a_real_module(self):
        from agent_core.portal import MODULES

        self.assertEqual(set(self.contract["modules"]), set(MODULES))

    def test_every_role_module_cell_matches_can_read_and_can_write(self):
        for role, modules in self.contract["access"].items():
            for module, level in modules.items():
                with self.subTest(role=role, module=module):
                    if level == "write":
                        self.assertTrue(can_write(module, role), f"{role}/{module} should be write")
                        self.assertTrue(can_read(module, role), f"{role}/{module} write implies read")
                    elif level == "read":
                        self.assertTrue(can_read(module, role), f"{role}/{module} should be read")
                        self.assertFalse(can_write(module, role), f"{role}/{module} should not be write")
                    elif level == "none":
                        self.assertFalse(can_read(module, role), f"{role}/{module} should have no access")
                        self.assertFalse(can_write(module, role), f"{role}/{module} should have no access")
                    else:
                        self.fail(f"unknown access level {level!r} for {role}/{module}")

    def test_the_contract_covers_every_non_md_role_the_matrix_defines(self):
        # md is intentionally handled as "write everything" by
        # permissions.py rather than stored per-module; the contract still
        # lists it explicitly so a human reading the JSON sees the whole
        # picture without having to know that convention.
        self.assertEqual(set(self.contract["access"]), {"md", "desk2", "desk1", "desk3", "desk4"})

    def test_md_is_write_on_every_module_both_here_and_in_the_contract(self):
        for module in self.contract["modules"]:
            self.assertEqual(self.contract["access"]["md"][module], "write")
            self.assertTrue(can_write(module, "md"))

    def test_bug1_desk2_sales_is_write_not_the_old_read_only(self):
        """Mani (desk2) saving an invoice must not 403."""
        self.assertEqual(self.contract["access"]["desk2"]["sales"], "write")
        self.assertTrue(can_write("sales", "desk2"))

    def test_bug2_desk1_has_read_on_both_tender_and_awarded(self):
        """Lijo (desk1) must be able to open the /tender page (tender
        tracking) AND read Awarded from it."""
        self.assertEqual(self.contract["access"]["desk1"]["tender"], "read")
        self.assertEqual(self.contract["access"]["desk1"]["awarded"], "read")
        self.assertTrue(can_read("tender", "desk1"))
        self.assertTrue(can_read("awarded", "desk1"))
        self.assertFalse(can_write("tender", "desk1"))
        self.assertFalse(can_write("awarded", "desk1"))


if __name__ == "__main__":
    unittest.main()
