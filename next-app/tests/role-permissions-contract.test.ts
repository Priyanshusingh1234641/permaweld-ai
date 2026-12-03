import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  AWARDED_ROLES,
  AWARDED_WRITE_ROLES,
  INVOICES_ROLES,
  INVOICES_WRITE_ROLES,
  QUOTATION_ROLES,
  TENDER_ROLES,
  TENDER_WRITE_ROLES,
} from "@/lib/domain/roles";
import type { Role } from "@/types/auth";

// The frontend half of the single-source-of-truth check. See
// tests/test_portal_permissions_contract.py (repo root) for the Python
// half — both load the SAME docs/permissions_matrix.json. Bug 1 (Mani
// blocked from saving an invoice) and Bug 2 (Lijo's sidebar "Awarded"
// link landing on /unavailable) were both caused by two independently-
// edited role lists for the same feature drifting apart; whoever next
// edits the matrix in only one place gets a failing test here instead
// of a live incident.

interface Contract {
  modules: string[];
  access: Record<string, Record<string, "read" | "write" | "none">>;
}

const contract: Contract = JSON.parse(
  readFileSync(join(__dirname, "..", "..", "docs", "permissions_matrix.json"), "utf-8")
);

const ALL_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];

// module -> { readRoles, writeRoles } derived from THIS file's own
// exported constants — the thing under test, not a copy of it.
const FRONTEND: Record<string, { read: Role[]; write: Role[] }> = {
  quotation: { read: QUOTATION_ROLES, write: QUOTATION_ROLES },
  tender: { read: TENDER_ROLES, write: TENDER_WRITE_ROLES },
  awarded: { read: AWARDED_ROLES, write: AWARDED_WRITE_ROLES },
  sales: { read: INVOICES_ROLES, write: INVOICES_WRITE_ROLES },
};

function levelFor(module: string, role: Role): "read" | "write" | "none" {
  const entry = FRONTEND[module];
  if (entry.write.includes(role)) return "write";
  if (entry.read.includes(role)) return "read";
  return "none";
}

describe("role-permissions-contract — frontend matches docs/permissions_matrix.json", () => {
  it("covers every module the contract defines", () => {
    expect(Object.keys(FRONTEND).sort()).toEqual([...contract.modules].sort());
  });

  for (const module of ["quotation", "tender", "awarded", "sales"] as const) {
    for (const role of ALL_ROLES) {
      it(`${role} on ${module} matches the contract`, () => {
        expect(levelFor(module, role)).toBe(contract.access[role][module]);
      });
    }
  }

  it("Bug 1 — desk2 (Mani) is WRITE on sales, not the old read-only", () => {
    expect(INVOICES_WRITE_ROLES).toContain("desk2");
    expect(contract.access.desk2.sales).toBe("write");
  });

  it("Bug 2 — desk1 (Lijo) can READ tender and awarded, cannot write either", () => {
    expect(TENDER_ROLES).toContain("desk1");
    expect(AWARDED_ROLES).toContain("desk1");
    expect(TENDER_WRITE_ROLES).not.toContain("desk1");
    expect(AWARDED_WRITE_ROLES).not.toContain("desk1");
  });

  it("AWARDED_ROLES/AWARDED_WRITE_ROLES are literal aliases of TENDER_ROLES/TENDER_WRITE_ROLES", () => {
    // The structural fix for Bug 2: not just equal VALUES (which could
    // still drift on a future edit to one but not the other) but the
    // same array reference, so editing one edits both.
    expect(AWARDED_ROLES).toBe(TENDER_ROLES);
    expect(AWARDED_WRITE_ROLES).toBe(TENDER_WRITE_ROLES);
  });

  it("desk4 has no access to any of the four modules", () => {
    for (const module of ["quotation", "tender", "awarded", "sales"] as const) {
      expect(levelFor(module, "desk4")).toBe("none");
    }
  });

  it("md is write on every module", () => {
    for (const module of ["quotation", "tender", "awarded", "sales"] as const) {
      expect(levelFor(module, "md")).toBe("write");
    }
  });
});
