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

// ---------------------------------------------------------------------------
// JARVIS Phase B — Universal Voice Navigation. RBAC coverage for the 34
// newly added navigation intents — one representative per distinct role
// array this phase introduces to command-intents.ts (DATA_ENTRY_ROLES,
// TENDER_ROLES, INVOICES_ROLES, RAG_SEARCH_ROLES), plus unauthorized-access
// checks proving a denied role never gets `allowed: true` and a named
// denial message (the real signal use-voice-commands.ts uses to refuse
// navigation — see its own `permission-denied` branch).
// ---------------------------------------------------------------------------
describe("Phase B — RBAC for the 34 newly added navigation intents", () => {
  it("Data Entry: every desk role allowed (DATA_ENTRY_ROLES = all 5 roles)", () => {
    const intent = findIntent("data_entry");
    for (const role of ALL_ROLES) {
      expect(checkVoicePermission(intent, role).allowed).toBe(true);
    }
  });

  // Widened 2026-12-03 (Bug 2, urgent fix): desk1 (Lijo) can now open the
  // /tender page too (read-only — the sidebar's "Awarded" link routes
  // there). Only desk3/desk4 are denied.
  it("Tender: md/desk2/desk1 allowed (TENDER_ROLES), desk3/desk4 denied", () => {
    const intent = findIntent("tender");
    for (const role of ["md", "desk2", "desk1"] as Role[]) {
      expect(checkVoicePermission(intent, role).allowed, role).toBe(true);
    }
    for (const role of ["desk3", "desk4"] as Role[]) {
      const result = checkVoicePermission(intent, role);
      expect(result.allowed, role).toBe(false);
      expect(result.deniedMessage).toBe("You don't have permission to access Tender.");
    }
  });

  // Widened 2026-12-03 (owner's desk clarification): desk2 (Tender) and
  // desk3 (Accounts) can now open the Sales Invoices page read-only —
  // desk2's list is scoped by FastAPI to the invoices that chain back to
  // their own quotations. Only desk4 (Stock) has no access. Writes remain
  // desk1+md and are enforced on the backend, not by this navigation gate.
  it("Invoices: md/desk1/desk2/desk3 may open the page, desk4 denied", () => {
    const intent = findIntent("invoices");
    for (const role of ["md", "desk1", "desk2", "desk3"] as Role[]) {
      expect(checkVoicePermission(intent, role).allowed, role).toBe(true);
    }
    expect(checkVoicePermission(intent, "desk4" as Role).allowed).toBe(false);
  });

  it("RAG Search / Doc Reader / Gmail: md, desk1, desk2, desk3 allowed (RAG_SEARCH_ROLES), desk4 denied — unauthorized access never slips through for Stock & Inventory's own desk", () => {
    for (const id of ["rag_search", "doc_reader", "gmail"]) {
      const intent = findIntent(id);
      for (const role of ["md", "desk1", "desk2", "desk3"] as Role[]) {
        expect(checkVoicePermission(intent, role).allowed).toBe(true);
      }
      const denied = checkVoicePermission(intent, "desk4");
      expect(denied.allowed).toBe(false);
      expect(denied.deniedMessage).toMatch(/don't have permission/);
    }
  });

  it("Stock Overview / Stock Movement: md and desk4 allowed (STOCK_ROLES), matching the pre-existing Stock Intelligence gate exactly", () => {
    for (const id of ["stock_overview", "stock_movement"]) {
      const intent = findIntent(id);
      expect(checkVoicePermission(intent, "md").allowed).toBe(true);
      expect(checkVoicePermission(intent, "desk4").allowed).toBe(true);
      for (const role of ["desk1", "desk2", "desk3"] as Role[]) {
        expect(checkVoicePermission(intent, role).allowed).toBe(false);
      }
    }
  });

  it("md-only new intents (Agent Insights, Learning Intelligence, Learning Data Review, Daily Business Report, Automation Center, Approval Center, Action Center): every desk role denied", () => {
    for (const id of [
      "agent_insights", "learning_intelligence", "learning_review", "daily_report",
      "automation_center", "approval_center", "action_center",
    ]) {
      const intent = findIntent(id);
      expect(checkVoicePermission(intent, "md").allowed).toBe(true);
      for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
        const result = checkVoicePermission(intent, role);
        expect(result.allowed).toBe(false);
      }
    }
  });

  it("Customer Follow-up: md, desk1, desk2 allowed, desk3/desk4 denied — matches the page's own RequireRole", () => {
    const intent = findIntent("quotation_followup");
    expect(checkVoicePermission(intent, "md").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk1").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk2").allowed).toBe(true);
    expect(checkVoicePermission(intent, "desk3").allowed).toBe(false);
    expect(checkVoicePermission(intent, "desk4").allowed).toBe(false);
  });

  it("AI Memory & Privacy: allowed for every real role (roles: [], same ALL_DESK_ROLES semantics as nav-config.ts's own gate on this exact page)", () => {
    const intent = findIntent("ai_memory");
    for (const role of ALL_ROLES) {
      expect(checkVoicePermission(intent, role).allowed).toBe(true);
    }
    expect(checkVoicePermission(intent, undefined).allowed).toBe(false);
  });

  it("every one of the 34 new intents denies every role when unauthenticated, with the standard sign-in message", () => {
    const newIds = [
      "data_entry", "sales_intelligence", "invoices", "tender", "visits", "pnl", "cash_flow", "gst", "salary",
      "working_capital", "customer_lookup", "customer_identity_review", "pattern_intelligence", "stock_overview",
      "stock_movement", "import_planning", "purchase_history", "historical_intelligence", "quarter_validation",
      "predictions", "presentation_maker", "doc_reader", "rag_search", "agent_insights", "recommendations",
      "ai_memory", "learning_intelligence", "learning_review", "daily_report", "quotation_followup",
      "automation_center", "approval_center", "action_center", "gmail",
    ];
    expect(newIds).toHaveLength(34);
    for (const id of newIds) {
      const result = checkVoicePermission(findIntent(id), undefined);
      expect(result.allowed).toBe(false);
      expect(result.deniedMessage).toMatch(/signed in/i);
    }
  });
});
