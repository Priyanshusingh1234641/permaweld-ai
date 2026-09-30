import { describe, expect, it } from "vitest";
import { matchIntent, normalizeTranscript } from "@/lib/voice/command-matcher";
import { VOICE_INTENTS } from "@/lib/voice/command-intents";

// Smart Features Phase 6 — Voice Intent Tests (Part 12). Verifies the
// deterministic matcher against exact commands, phrasing variations,
// case/whitespace variations, unknown commands, and genuine ambiguity —
// and that it never guesses.
//
// Phase 17 — SUGGESTED_COMMANDS (a static, role-blind 5-item suggestion
// list this file used to assert verbatim, per an earlier phase's Part 3
// spec) was removed from command-matcher.ts: a repo-wide search confirmed
// zero production imports remained after Phase 16 replaced its one real
// use (voice-transcript.tsx's failure-state suggestions) with the
// role-aware getAvailableVoiceIntents(). See PHASE17_VOICE_CLEANUP_REPORT.md.
describe("voice command matcher", () => {
  it("matches every intent's own first trigger exactly", () => {
    for (const intent of VOICE_INTENTS) {
      const match = matchIntent(intent.triggers[0]);
      expect(match.status).toBe("matched");
      expect(match.intent?.id).toBe(intent.id);
    }
  });

  it("matches phrasing variations from Part 2's examples", () => {
    expect(matchIntent("Open Sales").intent?.id).toBe("sales");
    expect(matchIntent("show me sales").intent?.id).toBe("sales"); // the bare "sales" trigger still matches as a whole word
    expect(matchIntent("show sales").intent?.id).toBe("sales");
    expect(matchIntent("take me to sales").intent?.id).toBe("sales");
    expect(matchIntent("Open Stock").intent?.id).toBe("stock");
    expect(matchIntent("how is the stock").intent?.id).toBe("stock");
    expect(matchIntent("Show Outstanding").intent?.id).toBe("outstanding");
    expect(matchIntent("what is today's outstanding").intent?.id).toBe("outstanding");
    expect(matchIntent("Open Quotations").intent?.id).toBe("quotations");
    expect(matchIntent("Open Dashboard").intent?.id).toBe("dashboard");
    expect(matchIntent("today's business summary").intent?.id).toBe("daily_summary");
  });

  it("is case-insensitive", () => {
    expect(matchIntent("OPEN SALES").intent?.id).toBe("sales");
    expect(matchIntent("oPeN sAlEs").intent?.id).toBe("sales");
  });

  it("tolerates surrounding/extra whitespace and punctuation", () => {
    expect(matchIntent("   open sales   ").intent?.id).toBe("sales");
    expect(matchIntent("open   sales").intent?.id).toBe("sales");
    expect(matchIntent("open sales!").intent?.id).toBe("sales");
    expect(matchIntent("open sales, please").intent?.id).toBe("sales");
  });

  it("normalizeTranscript lowercases, strips punctuation, and collapses whitespace", () => {
    expect(normalizeTranscript("  Open   Sales!! ")).toBe("open sales");
    expect(normalizeTranscript("What's the outstanding?")).toBe("what's the outstanding"); // apostrophes are preserved, not stripped
  });

  it("returns unknown for unrecognized/unsupported commands, never guessing", () => {
    expect(matchIntent("do a backflip").status).toBe("unknown");
    expect(matchIntent("what is the weather today").status).toBe("unknown");
    expect(matchIntent("").status).toBe("unknown");
    expect(matchIntent("   ").status).toBe("unknown");
  });

  it("word-boundary matching prevents 'repay' from matching the 'pay' blocked trigger", () => {
    const match = matchIntent("I need to repay the loan");
    expect(match.status).toBe("unknown");
  });

  it("longest-match-wins: 'open tally sync' decisively matches tally_sync, not the generic tally intent", () => {
    const match = matchIntent("open tally sync");
    expect(match.status).toBe("matched");
    expect(match.intent?.id).toBe("tally_sync");
  });

  it("the bare 'tally' phrase still resolves decisively to the Live Tally intent", () => {
    expect(matchIntent("tally").intent?.id).toBe("tally");
    expect(matchIntent("go to tally").intent?.id).toBe("tally");
  });

  it("bare 'admin' decisively navigates to Admin Users (Part 2's explicit example), not a fabricated ambiguity", () => {
    expect(matchIntent("admin").status).toBe("matched");
    expect(matchIntent("admin").intent?.id).toBe("admin_users");
    expect(matchIntent("open admin").intent?.id).toBe("admin_users");
  });

  it("a specific Admin Settings phrase still reaches admin_settings distinctly", () => {
    expect(matchIntent("open admin settings").intent?.id).toBe("admin_settings");
    expect(matchIntent("show settings").intent?.id).toBe("admin_settings");
  });

  it("flags a genuine cross-intent tie as ambiguous rather than guessing", () => {
    const scoped = [
      { id: "a", kind: "navigation" as const, label: "A", route: "/a", roles: [], triggers: ["open x"] },
      { id: "b", kind: "navigation" as const, label: "B", route: "/b", roles: [], triggers: ["open x"] },
    ];
    const match = matchIntent("open x", scoped);
    expect(match.status).toBe("ambiguous");
    expect(match.candidates?.map((c) => c.id).sort()).toEqual(["a", "b"]);
  });

  it("blocked intents are matched and take priority over any other intent", () => {
    expect(matchIntent("pay one lakh rupees").intent?.kind).toBe("blocked");
    expect(matchIntent("pay one lakh rupees").intent?.id).toBe("blocked_payment");
    expect(matchIntent("create an invoice").intent?.id).toBe("blocked_invoice");
    expect(matchIntent("send whatsapp").intent?.id).toBe("blocked_whatsapp");
    expect(matchIntent("send email").intent?.id).toBe("blocked_email");
    expect(matchIntent("modify tally").intent?.id).toBe("blocked_tally_write");
    expect(matchIntent("modify balance").intent?.id).toBe("blocked_balance");
    expect(matchIntent("buy stock").intent?.id).toBe("blocked_purchase");
  });

  it("Smart Features Phase 7 — 'show critical issues' matches the new Alert Center intent, and outstanding summary/business-status variants still resolve to their existing intents", () => {
    expect(matchIntent("show critical issues").intent?.id).toBe("critical_issues");
    expect(matchIntent("open command center").intent?.id).toBe("command_center");
    expect(matchIntent("outstanding summary").intent?.id).toBe("outstanding");
    expect(matchIntent("show today's business status").intent?.id).toBe("daily_summary");
  });

  it("'open ai command center' still resolves decisively to ai_command_center, not the new command_center intent, via longest-match-wins", () => {
    const match = matchIntent("open ai command center");
    expect(match.status).toBe("matched");
    expect(match.intent?.id).toBe("ai_command_center");
  });

  it("Smart Features Phase 8 — new advanced voice query phrases resolve to their intended real intents", () => {
    expect(matchIntent("how are sales").intent?.id).toBe("sales_summary");
    expect(matchIntent("how is sales").intent?.id).toBe("sales_summary");
    expect(matchIntent("sales summary").intent?.id).toBe("sales_summary");
    expect(matchIntent("how is business today").intent?.id).toBe("daily_summary");
    expect(matchIntent("show low stock items").intent?.id).toBe("stock");
    expect(matchIntent("show critical alerts").intent?.id).toBe("critical_issues");
    expect(matchIntent("what needs my attention").intent?.id).toBe("critical_issues");
  });

  it("'how are sales' resolves decisively to sales_summary, not the bare 'sales' navigation intent, via longest-match-wins", () => {
    const match = matchIntent("how are sales");
    expect(match.status).toBe("matched");
    expect(match.intent?.id).toBe("sales_summary");
    expect(match.intent?.kind).toBe("query");
  });

  it("bare 'sales' still resolves decisively to the Sales navigation page (unaffected by the new sales_summary intent)", () => {
    expect(matchIntent("sales").intent?.id).toBe("sales");
    expect(matchIntent("open sales").intent?.id).toBe("sales");
  });

  it("Smart Features Phase 9 — alert history voice phrases resolve to the new alert_history intent", () => {
    expect(matchIntent("show alert history").intent?.id).toBe("alert_history");
    expect(matchIntent("what issues are still active").intent?.id).toBe("alert_history");
    expect(matchIntent("which alerts have been active the longest").intent?.id).toBe("alert_history");
    expect(matchIntent("show resolved issues").intent?.id).toBe("alert_history");
    expect(matchIntent("which problems came back").intent?.id).toBe("alert_history");
    expect(matchIntent("any problem coming back repeatedly").intent?.id).toBe("alert_history");
  });

  it("'show alert history' never collides with the existing 'show alerts' (critical_issues) trigger", () => {
    expect(matchIntent("show alert history").intent?.id).toBe("alert_history");
    expect(matchIntent("show alerts").intent?.id).toBe("critical_issues");
  });

  it("Phase 27 — high-confidence Hinglish/Indian-English phrasing resolves to the same existing intents, never a new command", () => {
    expect(matchIntent("kitna outstanding hai").intent?.id).toBe("outstanding");
    expect(matchIntent("outstanding kitna hai").intent?.id).toBe("outstanding");
    expect(matchIntent("what's the outstanding").intent?.id).toBe("outstanding");
    expect(matchIntent("what's our outstanding").intent?.id).toBe("outstanding");
    expect(matchIntent("stock kitna hai").intent?.id).toBe("stock");
    expect(matchIntent("which stock is low").intent?.id).toBe("stock");
    expect(matchIntent("quotation ka status kya hai").intent?.id).toBe("quotation_intelligence");
  });

  it("every intent id in VOICE_INTENTS is unique", () => {
    const ids = VOICE_INTENTS.map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
