import { describe, expect, it } from "vitest";
import { checkVoicePermission } from "@/lib/voice/voice-permissions";
import { VOICE_INTENTS } from "@/lib/voice/command-intents";
import type { Role } from "@/types/auth";

const ALL_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];

function findIntent(id: string) {
  const intent = VOICE_INTENTS.find((i) => i.id === id);
  if (!intent) throw new Error(`missing intent ${id}`);
  return intent;
}

// Smart Features Phase 6 — Permission Tests (Part 12). Voice permissions
// must reuse lib/domain/roles.ts's existing arrays exactly (the same ones
// RequireRole gates the destination page with, and that
// tests/role-permissions.test.ts already verifies against the real backend
// requireRole() calls) — never a parallel system.
describe("voice permissions — checkVoicePermission", () => {
  it("denies every role when unauthenticated (role undefined)", () => {
    for (const intent of VOICE_INTENTS) {
      const result = checkVoicePermission(intent, undefined);
      expect(result.allowed).toBe(false);
      expect(result.deniedMessage).toMatch(/signed in/i);
    }
  });

  it("Admin Users/Settings: only md is allowed, all 4 desks are denied with an explicit page-named message", () => {
    const intent = findIntent("admin_users");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
      const result = checkVoicePermission(intent, role);
      expect(result.allowed).toBe(false);
      expect(result.deniedMessage).toBe("You don't have permission to access Admin Users.");
    }
  });

  it("Sales: md and desk1 allowed, desk2/desk3/desk4 denied — matches SALES_ROLES", () => {
    const intent = findIntent("sales");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk1").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk2").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk3").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk4").allowed).toBe(false);
  });

  it("Outstanding query: md and desk3 allowed (ACCOUNTS_ROLES) — matches the Outstanding Intelligence page gate", () => {
    const intent = findIntent("outstanding");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk3").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk1").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk2").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk4").allowed).toBe(false);
  });

  it("Stock query: md and desk4 allowed (STOCK_ROLES) — matches Smart Stock Intelligence's page gate", () => {
    const intent = findIntent("stock");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk4").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk1").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk2").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk3").allowed).toBe(false);
  });

  it("Daily Business Summary: md only — mirrors the backend's _require_md on the daily-summary endpoint", () => {
    const intent = findIntent("daily_summary");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
      expect(checkVoicePermission(intent, role).allowed).toBe(false);
    }
  });

  it("Smart Features Phase 8 — Sales Attention Summary: md only, mirroring daily-summary's own md-only gate", () => {
    const intent = findIntent("sales_summary");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
      expect(checkVoicePermission(intent, role).allowed).toBe(false);
    }
  });

  it("Quotation Intelligence: md, desk1, desk2 allowed (QUOTATION_ROLES)", () => {
    const intent = findIntent("quotation_intelligence");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk1").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk2").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk3").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk4").allowed).toBe(false);
  });

  it("Tally family (Live Tally / Tally Connect / Tally Sync): md only, for every desk role", () => {
    for (const id of ["tally", "tally_connect", "tally_sync"]) {
      const intent = findIntent(id);
      expect(checkVoicePermission(intent, "md").allowed).toBe(true);
      for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
        expect(checkVoicePermission(intent, role).allowed).toBe(false);
      }
    }
  });

  it("Command Center: md only — mirrors the Daily Business Intelligence summary's own md-only gate", () => {
    const intent = findIntent("command_center");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
      expect(checkVoicePermission(intent, role).allowed).toBe(false);
    }
  });

  it("Alert Center ('critical issues'): allowed for every real role — the page itself, not voice, decides which categories each role actually sees", () => {
    const intent = findIntent("critical_issues");
    for (const role of ALL_ROLES) {
      expect(checkVoicePermission(intent, role).allowed).toBe(true);
    }
    expect(checkVoicePermission(intent, undefined).allowed).toBe(false);
  });

  it("Smart Features Phase 9 — Alert History: allowed for every real role, denied when unauthenticated — the backend, not voice, decides which categories each role's history actually includes", () => {
    const intent = findIntent("alert_history");
    for (const role of ALL_ROLES) {
      expect(checkVoicePermission(intent, role).allowed).toBe(true);
    }
    expect(checkVoicePermission(intent, undefined).allowed).toBe(false);
  });

  it("blocked intents (roles: []) never gate on role — permission is not the reason they fail", () => {
    for (const intent of VOICE_INTENTS.filter((i) => i.kind === "blocked")) {
      for (const role of ALL_ROLES) {
        expect(checkVoicePermission(intent, role).allowed).toBe(true);
      }
    }
  });

  it("every non-blocked intent's roles array is a subset of the 5 real roles (no invented role values)", () => {
    for (const intent of VOICE_INTENTS.filter((i) => i.kind !== "blocked")) {
      for (const role of intent.roles) {
        expect(ALL_ROLES).toContain(role);
      }
    }
  });
});
