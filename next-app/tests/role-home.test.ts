import { describe, expect, it } from "vitest";
import { ROLE_HOME } from "@/stores/auth-store";
import { ACCOUNTS_ROLES, STOCK_ROLES } from "@/lib/domain/roles";

// Guards login's post-auth redirect (app/login/page.tsx) against sending a
// desk role to a page it isn't allowed on — every ROLE_HOME target must be
// a real page whose RequireRole allow-list actually includes that role
// (see lib/domain/roles.ts).
describe("ROLE_HOME", () => {
  it("routes md to the Command Center dashboard", () => {
    expect(ROLE_HOME.md).toBe("/dashboard");
  });

  it("routes desk1 to its Sales domain page (requireRole md,desk1)", () => {
    expect(ROLE_HOME.desk1).toBe("/sales");
  });

  it("routes desk2 to its Tender domain page (requireRole md,desk2)", () => {
    expect(ROLE_HOME.desk2).toBe("/tender");
  });

  // Phase 15, Part 10 — desk3/desk4 originally shared Data Entry as a
  // stand-in because neither had a domain page at Batch 2. Both have had
  // one since (Outstanding, Stock) — this was a stale mapping, not a new
  // page or permission, closed as a Role Journey Audit finding.
  it("routes desk3 to its Outstanding domain page (requireRole md,desk3 — ACCOUNTS_ROLES)", () => {
    expect(ROLE_HOME.desk3).toBe("/outstanding");
    expect(ACCOUNTS_ROLES).toContain("desk3");
  });

  it("routes desk4 to its Stock Overview domain page (requireRole md,desk4 — STOCK_ROLES)", () => {
    expect(ROLE_HOME.desk4).toBe("/stock");
    expect(STOCK_ROLES).toContain("desk4");
  });

  it("never routes any role to /unavailable", () => {
    for (const home of Object.values(ROLE_HOME)) {
      expect(home).not.toBe("/unavailable");
    }
  });

  it("never routes desk3 or desk4 back to the shared Data Entry fallback anymore", () => {
    expect(ROLE_HOME.desk3).not.toBe("/data-entry");
    expect(ROLE_HOME.desk4).not.toBe("/data-entry");
  });
});
