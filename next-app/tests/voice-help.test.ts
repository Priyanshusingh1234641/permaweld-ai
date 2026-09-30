import { describe, expect, it } from "vitest";
import { getAvailableVoiceIntents, VOICE_INTENTS } from "@/lib/voice/command-intents";
import type { Role } from "@/types/auth";

const ALL_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];

// Phase 15 — Voice Discoverability Audit. getAvailableVoiceIntents() backs
// the new "What can I say?" panel (components/voice/voice-help.tsx): it
// must never invent a permission, never surface a "blocked" demonstration
// intent as usable, and must match checkVoicePermission's own allow logic
// exactly for every real intent.
describe("getAvailableVoiceIntents", () => {
  it("returns nothing for an unauthenticated (undefined) role", () => {
    expect(getAvailableVoiceIntents(undefined)).toEqual([]);
  });

  it("never includes a 'blocked' kind intent for any role", () => {
    for (const role of ALL_ROLES) {
      const ids = getAvailableVoiceIntents(role).map((i) => i.id);
      for (const blocked of VOICE_INTENTS.filter((i) => i.kind === "blocked")) {
        expect(ids).not.toContain(blocked.id);
      }
    }
  });

  it("md sees every non-blocked intent", () => {
    const nonBlocked = VOICE_INTENTS.filter((i) => i.kind !== "blocked");
    expect(getAvailableVoiceIntents("md")).toHaveLength(nonBlocked.length);
  });

  it("desk1 sees Sales but not the md-only Dashboard or Admin Users intents", () => {
    const ids = getAvailableVoiceIntents("desk1").map((i) => i.id);
    expect(ids).toContain("sales");
    expect(ids).not.toContain("dashboard");
    expect(ids).not.toContain("admin_users");
  });

  it("every role sees the roles:[] Alert Center and Alert History intents", () => {
    for (const role of ALL_ROLES) {
      const ids = getAvailableVoiceIntents(role).map((i) => i.id);
      expect(ids).toContain("critical_issues");
      expect(ids).toContain("alert_history");
    }
  });

  it("matches checkVoicePermission's allow decision for every real intent and role", async () => {
    const { checkVoicePermission } = await import("@/lib/voice/voice-permissions");
    for (const role of ALL_ROLES) {
      const available = new Set(getAvailableVoiceIntents(role).map((i) => i.id));
      for (const intent of VOICE_INTENTS.filter((i) => i.kind !== "blocked")) {
        expect(available.has(intent.id)).toBe(checkVoicePermission(intent, role).allowed);
      }
    }
  });
});
