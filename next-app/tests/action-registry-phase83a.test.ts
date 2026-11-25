import { describe, expect, it } from "vitest";
import { buildNavigationHref, describeUiAction, isValidUiAction } from "@/lib/actions/action-registry";
import type { UiAction } from "@/types/ai-chat";

// Phase 83A — 5 new flat navigation action types backfilled onto
// previously answer-only tools (OPEN_RECOMMENDATIONS, OPEN_COMMAND_CENTER,
// OPEN_TALLY, OPEN_FORECASTING, OPEN_AI_MEMORY), added through the SAME
// 3-gate Action Registry Phase 72 built — no new validation mechanism.
// Mirrors action-registry.test.ts's own Phase 75 structure exactly. Routes
// verified against the real next-app/app/(dashboard)/ structure before
// writing these (recommendations/, command-center/, tally/, forecasting/,
// ai-memory/ all exist).

const FLAT_TYPES: UiAction["type"][] = ["OPEN_RECOMMENDATIONS", "OPEN_COMMAND_CENTER", "OPEN_TALLY", "OPEN_FORECASTING", "OPEN_AI_MEMORY"];
const EXPECTED_HREF: Record<string, string> = {
  OPEN_RECOMMENDATIONS: "/recommendations",
  OPEN_COMMAND_CENTER: "/command-center",
  OPEN_TALLY: "/tally",
  OPEN_FORECASTING: "/forecasting",
  OPEN_AI_MEMORY: "/ai-memory",
};

describe("action-registry — Phase 83A flat navigation backfills", () => {
  it.each(FLAT_TYPES)("isValidUiAction accepts a well-formed %s with empty parameters", (type) => {
    expect(isValidUiAction({ type, parameters: {}, risk_level: "READ_ONLY" })).toBe(true);
  });

  it.each(FLAT_TYPES)("isValidUiAction rejects %s carrying any unexpected parameter", (type) => {
    expect(isValidUiAction({ type, parameters: { extra: "x" }, risk_level: "READ_ONLY" })).toBe(false);
  });

  it.each(FLAT_TYPES)("isValidUiAction rejects %s claiming a non-READ_ONLY risk_level", (type) => {
    expect(isValidUiAction({ type, parameters: {}, risk_level: "WRITE" })).toBe(false);
  });

  it.each(FLAT_TYPES)("buildNavigationHref resolves %s to its real, existing route", (type) => {
    const action = { type, parameters: {}, risk_level: "READ_ONLY" } as UiAction;
    expect(buildNavigationHref(action)).toBe(EXPECTED_HREF[type]);
  });

  it.each(FLAT_TYPES)("describeUiAction returns a non-empty, human-readable label for %s", (type) => {
    const action = { type, parameters: {}, risk_level: "READ_ONLY" } as UiAction;
    const label = describeUiAction(action);
    expect(typeof label).toBe("string");
    expect(label.length).toBeGreaterThan(0);
  });

  it("the 5 new routes never collide with any existing OPEN_*/GENERATE_* href", () => {
    const existingHrefs = new Set([
      buildNavigationHref({ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "x", display_name: "x" }, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_OUTSTANDING", parameters: {}, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_SALES", parameters: {}, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_STOCK", parameters: {}, risk_level: "READ_ONLY" }),
      buildNavigationHref({ type: "OPEN_AUTOMATION_CENTER", parameters: {}, risk_level: "READ_ONLY" }),
    ]);
    for (const type of FLAT_TYPES) {
      expect(existingHrefs.has(EXPECTED_HREF[type])).toBe(false);
    }
  });

  it("OPEN_TALLY never resolves to the write/sync pages — Tally stays frozen", () => {
    const href = buildNavigationHref({ type: "OPEN_TALLY", parameters: {}, risk_level: "READ_ONLY" });
    expect(href).toBe("/tally");
    expect(href).not.toBe("/tally-connect");
    expect(href).not.toBe("/tally-sync");
  });

  it("every new flat type still requires exactly zero keys — a stray key is never silently tolerated", () => {
    for (const type of FLAT_TYPES) {
      expect(isValidUiAction({ type, parameters: { canonical_customer_id: "sneaked-in" }, risk_level: "READ_ONLY" })).toBe(false);
    }
  });
});

// Phase 83A — GENERATE_STOCK_REPORT_PDF, closing the "no stock PDF tool"
// gap the Phase 83 audit found. Reuses the EXISTING PDF-card rendering
// path (ui-action-card.tsx dispatches any `GENERATE_` prefix) — not a
// second download mechanism.
describe("action-registry — Phase 83A GENERATE_STOCK_REPORT_PDF", () => {
  const VALID: UiAction = { type: "GENERATE_STOCK_REPORT_PDF", parameters: { download_url: "/api/reports/stock" }, risk_level: "READ_ONLY" };

  it("isValidUiAction accepts the well-formed candidate", () => {
    expect(isValidUiAction(VALID)).toBe(true);
  });

  it("isValidUiAction rejects a missing download_url", () => {
    expect(isValidUiAction({ type: "GENERATE_STOCK_REPORT_PDF", parameters: {}, risk_level: "READ_ONLY" })).toBe(false);
  });

  it("isValidUiAction rejects an extra, unexpected parameter", () => {
    expect(isValidUiAction({ type: "GENERATE_STOCK_REPORT_PDF", parameters: { ...VALID.parameters, extra: "x" }, risk_level: "READ_ONLY" })).toBe(false);
  });

  it("isValidUiAction rejects a non-READ_ONLY risk_level", () => {
    expect(isValidUiAction({ ...VALID, risk_level: "WRITE" })).toBe(false);
  });

  it("buildNavigationHref returns null — this renders a PDF download card, not a navigation link", () => {
    expect(buildNavigationHref(VALID)).toBeNull();
  });

  it("describeUiAction returns a non-empty, human-readable label", () => {
    expect(describeUiAction(VALID)).toContain("Stock report");
  });
});
