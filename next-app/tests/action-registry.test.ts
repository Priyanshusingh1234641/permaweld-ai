import { describe, expect, it } from "vitest";
import { buildNavigationHref, describeUiAction, isValidUiAction } from "@/lib/actions/action-registry";
import type { UiAction } from "@/types/ai-chat";

// Phase 75 — the 4 new flat navigation action types (OPEN_OUTSTANDING,
// OPEN_SALES, OPEN_STOCK, OPEN_AUTOMATION_CENTER), added through the
// SAME 3-gate Action Registry Phase 72 built — no new validation
// mechanism. Routes verified against the real next-app/app/(dashboard)/
// structure before writing these (automation/, outstanding/,
// sales-intelligence/, stock-intelligence/ all exist).

const NEW_TYPES: UiAction["type"][] = ["OPEN_OUTSTANDING", "OPEN_SALES", "OPEN_STOCK", "OPEN_AUTOMATION_CENTER"];
const EXPECTED_HREF: Record<string, string> = {
  OPEN_OUTSTANDING: "/outstanding",
  OPEN_SALES: "/sales-intelligence",
  OPEN_STOCK: "/stock-intelligence",
  OPEN_AUTOMATION_CENTER: "/automation",
};

function makeAction(type: UiAction["type"]): UiAction {
  return { type, parameters: {} } as UiAction;
}

describe("action-registry — Phase 75 navigation actions", () => {
  it.each(NEW_TYPES)("isValidUiAction accepts a well-formed %s with empty parameters", (type) => {
    expect(isValidUiAction({ type, parameters: {}, risk_level: "READ_ONLY" })).toBe(true);
  });

  it.each(NEW_TYPES)("isValidUiAction rejects %s carrying any unexpected parameter", (type) => {
    expect(isValidUiAction({ type, parameters: { extra: "x" }, risk_level: "READ_ONLY" })).toBe(false);
  });

  it.each(NEW_TYPES)("isValidUiAction rejects %s claiming a non-READ_ONLY risk_level", (type) => {
    expect(isValidUiAction({ type, parameters: {}, risk_level: "WRITE" })).toBe(false);
  });

  it("isValidUiAction rejects a completely unknown action type", () => {
    expect(isValidUiAction({ type: "OPEN_EVERYTHING", parameters: {}, risk_level: "READ_ONLY" })).toBe(false);
  });

  it.each(NEW_TYPES)("buildNavigationHref resolves %s to its real, existing route", (type) => {
    const action = { type, parameters: {}, risk_level: "READ_ONLY" } as UiAction;
    expect(buildNavigationHref(action)).toBe(EXPECTED_HREF[type]);
  });

  it.each(NEW_TYPES)("describeUiAction returns a non-empty, human-readable label for %s", (type) => {
    const action = { type, parameters: {}, risk_level: "READ_ONLY" } as UiAction;
    const label = describeUiAction(action);
    expect(typeof label).toBe("string");
    expect(label.length).toBeGreaterThan(0);
  });

  it("the 4 new routes never collide with an existing OPEN_*/GENERATE_* href", () => {
    const existingHrefs = new Set([
      buildNavigationHref({ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "x", display_name: "x" }, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_QUOTATION", parameters: { quote_no: "Q-1" }, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_INVOICE", parameters: { invoice_no: "I-1" }, risk_level: "READ_ONLY" }),
    ]);
    for (const type of NEW_TYPES) {
      expect(existingHrefs.has(EXPECTED_HREF[type])).toBe(false);
    }
  });

  it("every new action type still requires exactly zero keys — a stray key is never silently tolerated", () => {
    for (const type of NEW_TYPES) {
      expect(isValidUiAction({ type, parameters: { canonical_customer_id: "sneaked-in" }, risk_level: "READ_ONLY" })).toBe(false);
    }
  });

  it("makeAction helper itself produces a shape isValidUiAction rejects (missing risk_level) — sanity check on the gate, not just the fixture", () => {
    for (const type of NEW_TYPES) {
      expect(isValidUiAction(makeAction(type))).toBe(false);
    }
  });
});

// Phase 77 — OPEN_PURCHASE_HISTORY, the one real UI destination Phase 76's
// own report flagged as missing. Unlike the 4 flat Phase 75 actions, this
// one DOES take parameters (same shape as OPEN_CUSTOMER) — the new
// /purchase-history page reads a ?party= query param, verified to exist
// against the real next-app/app/(dashboard)/ structure before adding this.
describe("action-registry — Phase 77 OPEN_PURCHASE_HISTORY", () => {
  const VALID: UiAction = { type: "OPEN_PURCHASE_HISTORY", parameters: { canonical_customer_id: "cid_abc", display_name: "ABC Engineers" }, risk_level: "READ_ONLY" };

  it("isValidUiAction accepts the well-formed candidate", () => {
    expect(isValidUiAction(VALID)).toBe(true);
  });

  it("isValidUiAction rejects a missing required parameter", () => {
    expect(isValidUiAction({ type: "OPEN_PURCHASE_HISTORY", parameters: { canonical_customer_id: "cid_abc" }, risk_level: "READ_ONLY" })).toBe(false);
  });

  it("isValidUiAction rejects an extra, unexpected parameter", () => {
    expect(isValidUiAction({ type: "OPEN_PURCHASE_HISTORY", parameters: { ...VALID.parameters, extra: "x" }, risk_level: "READ_ONLY" })).toBe(false);
  });

  it("isValidUiAction rejects a non-READ_ONLY risk_level", () => {
    expect(isValidUiAction({ ...VALID, risk_level: "WRITE" })).toBe(false);
  });

  it("buildNavigationHref resolves to the real /purchase-history route, pre-filtered by party", () => {
    expect(buildNavigationHref(VALID)).toBe("/purchase-history?party=ABC%20Engineers");
  });

  it("buildNavigationHref uses ?party=, never ?customer= — a deliberately distinct query param from /customer-lookup's own", () => {
    const href = buildNavigationHref(VALID) ?? "";
    expect(href).toContain("party=");
    expect(href).not.toContain("customer=");
  });

  it("describeUiAction returns a non-empty, human-readable label naming the party", () => {
    expect(describeUiAction(VALID)).toContain("ABC Engineers");
  });

  it("does not collide with any existing OPEN_*/GENERATE_* href", () => {
    const existingHrefs = new Set([
      buildNavigationHref({ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "x", display_name: "x" }, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_OUTSTANDING", parameters: {}, risk_level: "READ_ONLY" }),
    ]);
    expect(existingHrefs.has(buildNavigationHref(VALID))).toBe(false);
  });
});
