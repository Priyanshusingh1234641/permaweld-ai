import { describe, expect, it } from "vitest";
import { normalizeScreenContext } from "@/lib/screen-context";
import { ALL_NAV_ITEMS } from "@/components/layout/nav-config";

// Phase 90 — Screen-Aware JARVIS, Step 2/5. Pure-function coverage for the
// one place a raw browser pathname is turned into the (optional) screen
// context sent to the AI chat endpoint. The whitelist itself is
// nav-config.ts's real page list — these tests assert the NORMALIZATION
// behavior around that list, not the list's own contents (already covered
// by FULL_MIGRATION_AUDIT.md's 1:1 page audit).

describe("normalizeScreenContext", () => {
  it("returns undefined for a missing/null/undefined pathname — handled gracefully, never a guess", () => {
    expect(normalizeScreenContext(null)).toBeUndefined();
    expect(normalizeScreenContext(undefined)).toBeUndefined();
    expect(normalizeScreenContext("")).toBeUndefined();
  });

  it("returns every real nav-config route unchanged (a closed whitelist, not a re-derived pattern)", () => {
    for (const item of ALL_NAV_ITEMS) {
      expect(normalizeScreenContext(item.href)).toBe(item.href);
    }
  });

  it("normalizes the agents/[agentId] dynamic sub-route to its static parent label, never the real id", () => {
    expect(normalizeScreenContext("/agents/agent_sales_intelligence")).toBe("/agents");
    expect(normalizeScreenContext("/agents/anything-at-all")).toBe("/agents");
  });

  it("normalizes the approvals/[id] dynamic sub-route to its static parent label, never the real id", () => {
    expect(normalizeScreenContext("/approvals/appr_12345")).toBe("/approvals");
  });

  it("returns undefined for a completely unrecognized path — never passes an arbitrary raw string through", () => {
    expect(normalizeScreenContext("/some-page-that-does-not-exist")).toBeUndefined();
  });

  it("returns undefined for a path that merely starts with a known route's text but isn't it (no accidental prefix match on static routes)", () => {
    expect(normalizeScreenContext("/dashboard-extra")).toBeUndefined();
  });

  it("never includes anything resembling a query string or fragment, even if one is somehow present on the input", () => {
    // usePathname() itself never returns these, but this proves the
    // normalizer doesn't accidentally whitelist a path+query combination.
    expect(normalizeScreenContext("/dashboard?token=abc123")).toBeUndefined();
    expect(normalizeScreenContext("/dashboard#secret")).toBeUndefined();
  });

  it("is case-sensitive — an exact real route must match exactly, never a loose case-insensitive guess", () => {
    expect(normalizeScreenContext("/Dashboard")).toBeUndefined();
  });
});
