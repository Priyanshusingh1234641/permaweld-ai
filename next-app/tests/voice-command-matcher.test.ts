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

// ---------------------------------------------------------------------------
// JARVIS Phase B — Universal Voice Navigation. Expands local voice/chat
// navigation from the 19 routes command-intents.ts already covered to all
// 53 real nav-config.ts routes. One table-driven test per new route (every
// registered route gets its own navigation assertion), plus alias,
// ambiguity-regression, and Hinglish-phrase coverage for the 34 additions.
// ---------------------------------------------------------------------------
import { ALL_NAV_ITEMS } from "@/components/layout/nav-config";

// Route -> canonical trigger phrase to speak for each of the 34 NEW routes
// this phase adds. Deliberately the intent's own full "open X" phrase, not
// its bare label, so this doubles as a sanity check that the trigger
// itself actually reaches the intended route end-to-end through the real
// matcher, not just that the intent object exists.
const PHASE_B_NEW_ROUTE_COMMANDS: Record<string, string> = {
  "/data-entry": "open data entry",
  "/sales-intelligence": "open sales intelligence",
  "/invoices": "open invoices",
  "/tender": "open tender",
  "/visits": "open visits",
  "/pnl": "open pnl",
  "/cash-flow": "open cash flow",
  "/gst": "open gst",
  "/salary": "open salary",
  "/working-capital": "open working capital",
  "/customer-lookup": "open customer lookup",
  "/customer-identity-review": "open customer identity review",
  "/pattern-intelligence": "open pattern intelligence",
  "/stock": "stock overview",
  "/stock-movement": "stock movement",
  "/import-planning": "open import planning",
  "/purchase-history": "open purchase history",
  "/historical-intelligence": "open historical intelligence",
  "/quarter-validation": "open quarter validation",
  "/predictions": "open predictions",
  "/presentation": "open presentation maker",
  "/doc-reader": "open doc reader",
  "/rag-search": "open rag search",
  "/insights": "open agent insights",
  "/recommendations": "open recommendations",
  "/ai-memory": "open ai memory",
  "/learning-intelligence": "open learning intelligence",
  "/learning-review": "open learning review",
  "/daily-report": "open daily business report",
  "/quotation-followup": "open customer follow up",
  "/automation": "open automation center",
  "/approvals": "open approval center",
  "/action-center": "open action center",
  "/gmail": "open gmail",
};

describe("Phase B — Universal Voice Navigation (34 newly added routes)", () => {
  it("every one of the 34 new routes has exactly one navigation table entry here", () => {
    expect(Object.keys(PHASE_B_NEW_ROUTE_COMMANDS)).toHaveLength(34);
  });

  it.each(Object.entries(PHASE_B_NEW_ROUTE_COMMANDS))(
    "%s: speaking %j resolves to a matched navigation intent targeting that exact route",
    (route, phrase) => {
      const match = matchIntent(phrase);
      expect(match.status).toBe("matched");
      expect(match.intent?.kind).toBe("navigation");
      expect(match.intent?.route).toBe(route);
    }
  );

  it("every real nav-config.ts route (53 total) is reachable through at least one VOICE_INTENTS entry", () => {
    const navRoutes = new Set(ALL_NAV_ITEMS.map((item) => item.href));
    const voiceRoutes = new Set(VOICE_INTENTS.map((i) => i.route).filter((r): r is string => Boolean(r)));
    const missing = [...navRoutes].filter((r) => !voiceRoutes.has(r));
    expect(missing).toEqual([]);
  });

  it("aliases/variations resolve correctly for a representative sample of the new intents", () => {
    expect(matchIntent("show data entry").intent?.id).toBe("data_entry");
    expect(matchIntent("go to data entry").intent?.id).toBe("data_entry");
    expect(matchIntent("take me to invoices").intent?.id).toBe("invoices");
    expect(matchIntent("find customer").intent?.id).toBe("customer_lookup");
    expect(matchIntent("look up customer").intent?.id).toBe("customer_lookup");
    expect(matchIntent("profit and loss").intent?.id).toBe("pnl");
    expect(matchIntent("show p and l").intent?.id).toBe("pnl");
    expect(matchIntent("show gst report").intent?.id).toBe("gst");
    expect(matchIntent("check email").intent?.id).toBe("gmail");
    expect(matchIntent("go to gmail").intent?.id).toBe("gmail");
    expect(matchIntent("make a presentation").intent?.id).toBe("presentation_maker");
    expect(matchIntent("document reader").intent?.id).toBe("doc_reader");
    expect(matchIntent("search documents").intent?.id).toBe("rag_search");
  });

  it("Hinglish/Indian-English phrasing resolves correctly for the new intents, same pattern as the pre-existing Phase 27 variants", () => {
    expect(matchIntent("gst dikhao").intent?.id).toBe("gst");
    expect(matchIntent("gst batao").intent?.id).toBe("gst");
    expect(matchIntent("salary dikhao").intent?.id).toBe("salary");
    expect(matchIntent("pnl dikhao").intent?.id).toBe("pnl");
    expect(matchIntent("purchase history dikhao").intent?.id).toBe("purchase_history");
  });

  it("ambiguous/clarification handling is unaffected: an unrecognized page name still returns 'unknown', never a guess", () => {
    expect(matchIntent("open the thingy page").status).toBe("unknown");
    expect(matchIntent("show me that one report thing").status).toBe("unknown");
  });

  it("new Stock Overview (/stock) and Stock Movement (/stock-movement) never collide with the pre-existing Stock Intelligence query intent", () => {
    expect(matchIntent("stock overview").intent?.id).toBe("stock_overview");
    expect(matchIntent("open stock overview").intent?.id).toBe("stock_overview");
    expect(matchIntent("stock movement").intent?.id).toBe("stock_movement");
    expect(matchIntent("open stock movement").intent?.id).toBe("stock_movement");
    // Regression — the pre-existing bare/short Stock Intelligence triggers
    // must still resolve exactly as before, completely unaffected.
    expect(matchIntent("open stock").intent?.id).toBe("stock");
    expect(matchIntent("current stock").intent?.id).toBe("stock");
  });

  it("new Sales Intelligence (/sales-intelligence) never collides with the pre-existing bare Sales navigation intent", () => {
    expect(matchIntent("open sales intelligence").intent?.id).toBe("sales_intelligence");
    expect(matchIntent("sales intelligence").intent?.id).toBe("sales_intelligence");
    // Regression — bare "sales" and "how are sales" must still resolve
    // exactly as before (sales / sales_summary), unaffected by this phase.
    expect(matchIntent("sales").intent?.id).toBe("sales");
    expect(matchIntent("open sales").intent?.id).toBe("sales");
    expect(matchIntent("how are sales").intent?.id).toBe("sales_summary");
  });

  it("new Invoices navigation never collides with the pre-existing blocked_invoice refusal (singular vs plural word-boundary)", () => {
    expect(matchIntent("open invoices").intent?.id).toBe("invoices");
    expect(matchIntent("show invoices").intent?.id).toBe("invoices");
    // Regression — the write-action refusal must still fire for its own
    // singular-noun phrases, unaffected by the new plural-noun intent.
    expect(matchIntent("create an invoice").intent?.id).toBe("blocked_invoice");
    expect(matchIntent("modify invoice").intent?.id).toBe("blocked_invoice");
  });

  it("new Gmail navigation never collides with the pre-existing blocked_email refusal (different leading verb)", () => {
    expect(matchIntent("open gmail").intent?.id).toBe("gmail");
    expect(matchIntent("check email").intent?.id).toBe("gmail");
    expect(matchIntent("check my email").intent?.id).toBe("gmail");
    // Regression — the write-action refusal must still fire unaffected.
    expect(matchIntent("send email").intent?.id).toBe("blocked_email");
    expect(matchIntent("send an email").intent?.id).toBe("blocked_email");
  });

  it("new Daily Business Report never collides with the pre-existing daily_summary/daily_intelligence intents (different whole words)", () => {
    expect(matchIntent("open daily business report").intent?.id).toBe("daily_report");
    expect(matchIntent("daily report").intent?.id).toBe("daily_report");
    // Regression — unaffected.
    expect(matchIntent("daily business summary").intent?.id).toBe("daily_summary");
    expect(matchIntent("daily intelligence").intent?.id).toBe("daily_intelligence");
    expect(matchIntent("daily briefing").intent?.id).toBe("daily_intelligence");
  });

  it("new Customer Follow-up never collides with the pre-existing Collection Follow-Up Priority query intent (different whole phrase)", () => {
    expect(matchIntent("open customer follow up").intent?.id).toBe("quotation_followup");
    expect(matchIntent("quotation follow up").intent?.id).toBe("quotation_followup");
    // Regression — unaffected.
    expect(matchIntent("who should i follow up with today").intent?.id).toBe("follow_up_priority");
    expect(matchIntent("follow up priority").intent?.id).toBe("follow_up_priority");
  });

  it("the full regression suite of the original 19 pre-Phase-B routes still resolves unchanged", () => {
    expect(matchIntent("open dashboard").intent?.id).toBe("dashboard");
    expect(matchIntent("sales").intent?.id).toBe("sales");
    expect(matchIntent("open quotations").intent?.id).toBe("quotations");
    expect(matchIntent("tally").intent?.id).toBe("tally");
    expect(matchIntent("tally connect").intent?.id).toBe("tally_connect");
    expect(matchIntent("tally sync").intent?.id).toBe("tally_sync");
    expect(matchIntent("open reports").intent?.id).toBe("reports");
    expect(matchIntent("open forecasting").intent?.id).toBe("forecasting");
    expect(matchIntent("daily intelligence").intent?.id).toBe("daily_intelligence");
    expect(matchIntent("open analytics").intent?.id).toBe("analytics");
    expect(matchIntent("ai command center").intent?.id).toBe("ai_command_center");
    expect(matchIntent("command deck").intent?.id).toBe("command_deck");
    expect(matchIntent("admin users").intent?.id).toBe("admin_users");
    expect(matchIntent("admin settings").intent?.id).toBe("admin_settings");
    expect(matchIntent("command center").intent?.id).toBe("command_center");
    expect(matchIntent("open stock").intent?.id).toBe("stock");
    expect(matchIntent("open outstanding").intent?.id).toBe("outstanding");
    expect(matchIntent("show alerts").intent?.id).toBe("critical_issues");
    expect(matchIntent("show alert history").intent?.id).toBe("alert_history");
  });

  // Unify-the-assistant, Step 3 — every navigation intent now has a
  // "<phrase> kholo"/"<phrase> dikhao" Hinglish trigger pair (the task's
  // own named examples: "stock page kholo", "approvals dikhao"), except
  // pnl/gst/salary/purchase_history, which already had their own
  // Hinglish phrasing from an earlier phase. Since text and voice both
  // run through this SAME matchIntent() (see hooks/use-voice-commands.ts's
  // handleTranscript — the one pipeline the header bar's typed input,
  // Command Deck, and spoken commands all now share), this is the one
  // place this coverage needs testing, not per-entry-point.
  describe("Hinglish 'kholo'/'dikhao' navigation triggers (unify-the-assistant, Step 3)", () => {
    it("the task's own two named examples resolve unambiguously", () => {
      expect(matchIntent("stock page kholo").intent?.id).toBe("stock_overview");
      expect(matchIntent("approvals dikhao").intent?.id).toBe("approval_center");
    });

    it("every navigation-kind intent except the pre-existing Hinglish ones has at least one 'kholo' and one 'dikhao' trigger", () => {
      const alreadyHinglish = new Set(["pnl", "gst", "salary", "purchase_history"]);
      for (const intent of VOICE_INTENTS) {
        if (intent.kind !== "navigation" || alreadyHinglish.has(intent.id)) continue;
        const hasKholo = intent.triggers.some((t) => t.includes("kholo"));
        const hasDikhao = intent.triggers.some((t) => t.includes("dikhao"));
        expect(hasKholo, `${intent.id} has no 'kholo' trigger`).toBe(true);
        expect(hasDikhao, `${intent.id} has no 'dikhao' trigger`).toBe(true);
      }
    });

    it("every intent's own new Hinglish trigger resolves back to that exact intent, never a different or ambiguous one", () => {
      const alreadyHinglish = new Set(["pnl", "gst", "salary", "purchase_history"]);
      for (const intent of VOICE_INTENTS) {
        if (intent.kind !== "navigation" || alreadyHinglish.has(intent.id)) continue;
        const kholoTrigger = intent.triggers.find((t) => t.includes("kholo"));
        const dikhaoTrigger = intent.triggers.find((t) => t.includes("dikhao"));
        expect(matchIntent(kholoTrigger!).intent?.id, kholoTrigger).toBe(intent.id);
        expect(matchIntent(dikhaoTrigger!).intent?.id, dikhaoTrigger).toBe(intent.id);
      }
    });
  });
});
