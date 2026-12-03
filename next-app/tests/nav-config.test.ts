import { describe, expect, it } from "vitest";
import { NAV_GROUPS, ALL_NAV_ITEMS, getVisibleNavGroups } from "@/components/layout/nav-config";

// Guards the explicit decisions from the approved migration plan: no
// invented Reconciliation or Roles-management page anywhere in the nav,
// and no real existing feature silently dropped.
describe("nav-config", () => {
  it("never includes a Reconciliation item anywhere", () => {
    expect(ALL_NAV_ITEMS.some((i) => /reconciliation/i.test(i.label))).toBe(false);
  });

  it("never includes a standalone Roles-management item", () => {
    expect(ALL_NAV_ITEMS.some((i) => i.label === "Roles")).toBe(false);
  });

  it("includes every real feature the migration audit found, not just the original target tree", () => {
    const labels = ALL_NAV_ITEMS.map((i) => i.label);
    for (const required of ["Awarded", "Data Entry", "Analytics", "Quarter Validation", "Predictions", "Presentation Maker", "Doc Reader", "Gmail", "Reports", "Visits", "Customer Lookup", "Working Capital", "Historical Intelligence", "Stock Intelligence"]) {
      expect(labels).toContain(required);
    }
  });

  it("keeps the AI Command Center name exclusive to the Agent Core page, not the legacy briefing page", () => {
    const aiCommandCenter = ALL_NAV_ITEMS.find((i) => i.label === "AI Command Center");
    expect(aiCommandCenter?.href).toBe("/agents");
    expect(ALL_NAV_ITEMS.some((i) => i.label === "Daily Intelligence")).toBe(true);
  });

  it("has no duplicate hrefs", () => {
    const hrefs = ALL_NAV_ITEMS.map((i) => i.href);
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });

  it("marks every currently-built page as not comingSoon", () => {
    for (const href of [
      "/dashboard",
      "/agents",
      "/automation",
      "/approvals",
      "/insights",
      "/data-entry",
      "/sales",
      "/quotations",
      "/invoices",
      "/tender",
      "/pnl",
      "/cash-flow",
      "/gst",
      "/outstanding",
      "/salary",
      "/stock",
      "/stock-movement",
      "/import-planning",
      "/tally",
      "/tally-connect",
      "/tally-sync",
      "/visits",
      "/customer-lookup",
      "/daily-intelligence",
      "/forecasting",
      "/rag-search",
      "/predictions",
      "/analytics",
      "/quarter-validation",
      "/reports",
      "/presentation",
      "/doc-reader",
      "/gmail",
      "/admin/users",
      "/admin/settings",
      "/working-capital",
      "/historical-intelligence",
      "/stock-intelligence",
    ]) {
      const item = ALL_NAV_ITEMS.find((i) => i.href === href);
      expect(item?.comingSoon).toBeFalsy();
    }
  });

  it("has zero comingSoon items left — every real feature in the approved nav structure is now built (Batch 6 milestone)", () => {
    expect(ALL_NAV_ITEMS.every((i) => !i.comingSoon)).toBe(true);
  });

  // Phase 81 — "CA Chat" retired (see nav-config.ts's own Phase 81
  // comment): its one unique capability (P&L/GST/Salary/Working-Capital/
  // OD Q&A) was migrated to the main /api/ai/chat path in Phase 79
  // (get_financial_summary). The dedicated test for its nav entry is
  // removed along with the entry itself — there is nothing left to test.

  it("includes Working Capital — the last deferred Accounts-domain item, built this batch", () => {
    const item = ALL_NAV_ITEMS.find((i) => i.href === "/working-capital");
    expect(item?.label).toBe("Working Capital");
    expect(item?.comingSoon).toBeFalsy();
  });

  it("includes Tally Connect — a real page the originally-approved tree omitted, added this batch", () => {
    const item = ALL_NAV_ITEMS.find((i) => i.href === "/tally-connect");
    expect(item?.label).toBe("Tally Connect");
    expect(item?.comingSoon).toBeFalsy();
  });

  it("groups match the approved navigation structure", () => {
    const groupLabels = NAV_GROUPS.map((g) => g.label);
    expect(groupLabels).toEqual([
      "Overview",
      "Operations",
      // Mani's 21 May email asks for Quotations / Awarded / Sales
      // Invoices under one group instead of scattered through Operations.
      "Tenders & Sales",
      "Accounts",
      "Inventory",
      "Tally",
      "Intelligence",
      "AI & Automation",
      "Communication",
      "Admin",
    ]);
  });

  // Phase 15, Part 10 — every item must carry a real, non-empty roles array
  // matching its destination page's actual RequireRole gate (verified by
  // direct grep of every page file this phase — see
  // PHASE15_FEATURE_DISCOVERABILITY_AUDIT.md). These tests lock in the
  // most important/least-obvious ones so a future edit can't silently
  // re-introduce the "every item shown to every role" gap this phase closed.
  describe("roles (Phase 15 nav-visibility filtering)", () => {
    it("every nav item has a non-empty roles array", () => {
      for (const item of ALL_NAV_ITEMS) {
        expect(item.roles.length).toBeGreaterThan(0);
      }
    });

    it("Dashboard and Command Center are md-only, matching their real page gates", () => {
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/dashboard")?.roles).toEqual(["md"]);
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/command-center")?.roles).toEqual(["md"]);
    });

    it("Alert Center and Alert History are visible to all 5 real roles, matching their real page gates", () => {
      const allRoles = ["md", "desk1", "desk2", "desk3", "desk4"];
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/alert-center")?.roles).toEqual(allRoles);
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/alert-history")?.roles).toEqual(allRoles);
    });

    // RBAC audit fix (2026-11-19, Fix 4) — app/(dashboard)/doc-reader/
    // page.tsx's own RequireRole is DATA_ENTRY_ROLES (all 5 roles,
    // widened in MASTER TASK v4 Phase 3 specifically so desk4 could use
    // the Challan Vision OCR tab the page shows desk4 exclusively; the
    // pre-existing Invoice/PO tab stays RAG_SEARCH_ROLES-only,
    // internally, regardless of what this nav item shows). This nav
    // entry must match that real page gate exactly, same convention as
    // every other item in this file — previously it was RAG_SEARCH_ROLES
    // (missing desk4), so desk4 could never discover the page at all.
    it("Doc Reader is visible to all 5 real roles, matching its real page gate (DATA_ENTRY_ROLES) — Fix 4", () => {
      const allRoles = ["md", "desk1", "desk2", "desk3", "desk4"];
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/doc-reader")?.roles).toEqual(allRoles);
    });

    it("Admin (Users, Settings) is md-only", () => {
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/admin/users")?.roles).toEqual(["md"]);
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/admin/settings")?.roles).toEqual(["md"]);
    });

    it("Customer Lookup is md-only (INTELLIGENCE_ROLES) even though it's filed under the Accounts nav group", () => {
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/customer-lookup")?.roles).toEqual(["md"]);
    });

    it("Import Planning is md-only (TALLY_ROLES) even though it's filed under the Inventory nav group", () => {
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/import-planning")?.roles).toEqual(["md"]);
    });

    it("Phase 23: Learning Intelligence is md-only", () => {
      expect(ALL_NAV_ITEMS.find((i) => i.href === "/learning-intelligence")?.roles).toEqual(["md"]);
    });
  });

  describe("getVisibleNavGroups", () => {
    it("returns nothing for an unauthenticated (undefined) role", () => {
      expect(getVisibleNavGroups(undefined)).toEqual([]);
    });

    it("md sees every group and every item (md has the widest access of any real role)", () => {
      const visible = getVisibleNavGroups("md");
      const visibleHrefs = visible.flatMap((g) => g.items.map((i) => i.href));
      expect(visibleHrefs.length).toBe(ALL_NAV_ITEMS.length);
    });

    it("desk1 sees Sales and Sales Intelligence but never Stock Intelligence or Admin", () => {
      const visible = getVisibleNavGroups("desk1");
      const hrefs = visible.flatMap((g) => g.items.map((i) => i.href));
      expect(hrefs).toContain("/sales");
      expect(hrefs).toContain("/sales-intelligence");
      expect(hrefs).not.toContain("/stock-intelligence");
      expect(hrefs).not.toContain("/admin/users");
      expect(hrefs).not.toContain("/dashboard");
    });

    it("desk4 sees the Inventory group's Stock pages but not Import Planning (md-only within that same group)", () => {
      const visible = getVisibleNavGroups("desk4");
      const inventoryGroup = visible.find((g) => g.label === "Inventory");
      const hrefs = inventoryGroup?.items.map((i) => i.href) ?? [];
      expect(hrefs).toContain("/stock");
      expect(hrefs).toContain("/stock-intelligence");
      expect(hrefs).not.toContain("/import-planning");
    });

    it("every desk role sees Alert Center and Alert History", () => {
      for (const role of ["md", "desk1", "desk2", "desk3", "desk4"] as const) {
        const hrefs = getVisibleNavGroups(role).flatMap((g) => g.items.map((i) => i.href));
        expect(hrefs).toContain("/alert-center");
        expect(hrefs).toContain("/alert-history");
      }
    });

    // RBAC audit fix (2026-11-19, Fix 4) — every real role can now
    // discover Doc Reader from the sidebar, matching the page's own
    // RequireRole (DATA_ENTRY_ROLES). The page itself (unchanged by this
    // fix) decides what desk4 actually sees once there — just the
    // Challan tab, never Invoice/PO.
    it("every real role sees Doc Reader in the sidebar, including desk4 (previously missing — Fix 4)", () => {
      for (const role of ["md", "desk1", "desk2", "desk3", "desk4"] as const) {
        const hrefs = getVisibleNavGroups(role).flatMap((g) => g.items.map((i) => i.href));
        expect(hrefs).toContain("/doc-reader");
      }
    });

    it("drops a group entirely when none of its items are visible to the role (e.g. desk1 has no Admin access)", () => {
      const visible = getVisibleNavGroups("desk1");
      expect(visible.some((g) => g.label === "Admin")).toBe(false);
    });

    it("never shows a comingSoon-only stale group and never invents an item beyond ALL_NAV_ITEMS", () => {
      for (const role of ["md", "desk1", "desk2", "desk3", "desk4"] as const) {
        const hrefs = getVisibleNavGroups(role).flatMap((g) => g.items.map((i) => i.href));
        for (const href of hrefs) {
          expect(ALL_NAV_ITEMS.some((i) => i.href === href)).toBe(true);
        }
      }
    });
  });
});
