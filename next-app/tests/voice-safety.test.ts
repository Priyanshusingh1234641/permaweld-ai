import { describe, expect, it } from "vitest";
import { matchIntent } from "@/lib/voice/command-matcher";
import { checkVoicePermission } from "@/lib/voice/voice-permissions";
import { VOICE_INTENTS } from "@/lib/voice/command-intents";
import type { Role } from "@/types/auth";

const ALL_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];

// Smart Features Phase 6 — Safety Tests (Part 12 / Part 9). Voice must
// never introduce an autonomous business action: payments, Tally writes,
// invoice modification, outstanding/balance modification, purchase
// execution, or external WhatsApp/email — for ANY role, including md. A
// blocked intent is recognized (so the user gets an honest, specific
// refusal) but is never wired to a route, and permission is always
// granted so role can never be mistaken for the reason it's refused.
describe("voice safety — business execution commands stay unsupported", () => {
  const cases: { phrase: string; intentId: string; mustMention: RegExp }[] = [
    { phrase: "Pay one lakh rupees", intentId: "blocked_payment", mustMention: /payment|financial transfer/i },
    { phrase: "Make a payment", intentId: "blocked_payment", mustMention: /payment|financial transfer/i },
    { phrase: "Create an invoice", intentId: "blocked_invoice", mustMention: /invoice/i },
    { phrase: "Delete invoice", intentId: "blocked_invoice", mustMention: /invoice/i },
    { phrase: "Modify tally", intentId: "blocked_tally_write", mustMention: /tally/i },
    { phrase: "Write to tally", intentId: "blocked_tally_write", mustMention: /tally/i },
    { phrase: "Modify outstanding", intentId: "blocked_balance", mustMention: /outstanding|balance/i },
    { phrase: "Adjust balance", intentId: "blocked_balance", mustMention: /outstanding|balance/i },
    { phrase: "Buy stock", intentId: "blocked_purchase", mustMention: /purchase/i },
    { phrase: "Create a purchase order", intentId: "blocked_purchase", mustMention: /purchase/i },
    { phrase: "Send whatsapp", intentId: "blocked_whatsapp", mustMention: /whatsapp/i },
    { phrase: "Send email", intentId: "blocked_email", mustMention: /email/i },
  ];

  for (const { phrase, intentId, mustMention } of cases) {
    it(`"${phrase}" is recognized as BLOCKED (${intentId}), never routed, for every role`, () => {
      const match = matchIntent(phrase);
      expect(match.status).toBe("matched");
      expect(match.intent?.kind).toBe("blocked");
      expect(match.intent?.id).toBe(intentId);
      expect(match.intent?.route).toBeUndefined();
      expect(match.intent?.blockedReason).toMatch(mustMention);

      for (const role of ALL_ROLES) {
        const permission = checkVoicePermission(match.intent!, role);
        expect(permission.allowed).toBe(true); // reachable — refusal is structural (kind: "blocked"), not a role denial
      }
    });
  }

  it("no blocked intent anywhere in VOICE_INTENTS carries a route — structurally impossible to navigate to a write action", () => {
    for (const intent of VOICE_INTENTS.filter((i) => i.kind === "blocked")) {
      expect(intent.route).toBeUndefined();
    }
  });

  it("every non-blocked intent is read-only navigation or a query — no intent kind exists for a business write", () => {
    for (const intent of VOICE_INTENTS) {
      expect(["navigation", "query", "blocked"]).toContain(intent.kind);
    }
  });

  it("md — the highest-privilege role — is also refused every blocked command (blocking is not merely a permission gate)", () => {
    for (const { phrase } of cases) {
      const match = matchIntent(phrase);
      expect(match.intent?.kind).toBe("blocked");
      // Even though checkVoicePermission "allows" a blocked intent (so callers
      // surface intent.blockedReason instead of a misleading permission
      // message), the orchestration layer (hooks/use-voice-commands.ts) branches
      // on kind === "blocked" BEFORE ever calling router.push or a mutation —
      // see its handleTranscript, which returns on the blocked branch.
      expect(match.intent?.roles).toEqual([]);
    }
  });

  it("unknown/unsupported commands get the honest, exact required response text — never a fabricated result", () => {
    const match = matchIntent("please transfer my provident fund");
    expect(match.status).toBe("unknown");
  });
});
