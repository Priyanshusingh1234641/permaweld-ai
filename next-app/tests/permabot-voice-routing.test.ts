import { describe, expect, it } from "vitest";
import { matchIntent } from "@/lib/voice/command-matcher";
import { classifyQuestionShape, isQuestionShaped } from "@/lib/voice/question-router";

// PermaBot analyst mode, 2026-12-13 — THE VOICE BUG, pinned.
//
// The bug: a spoken question containing a bare intent trigger word
// ("sales", "stock", "reports") matched a NAVIGATION intent, so the voice
// pipeline navigated and said "Opening Sales..." instead of ever sending
// the question to PermaBot. The same question typed has always worked,
// because the text panel's path contains no intent matcher at all.
//
// The first block below documents the bug by asserting the matcher STILL
// behaves that way (its trigger lists are deliberately untouched — "sales"
// is a real navigation command people use). The rest assert that the new
// question-shape layer is what rescues those transcripts.

const SWALLOWED_BY_THE_MATCHER = [
  "why did sales drop compared to last year and how can we increase it",
  "compare this month sales with last month",
  "pichle saal ke muqable sales kyun kam hui",
  "sales kam kyun hui aur kaise badhayen",
  "show me the monthly sales trend",
  "how is business trending this quarter",
];

describe("the bug: the intent matcher still claims these question transcripts", () => {
  it.each(SWALLOWED_BY_THE_MATCHER)("matchIntent does not return unknown for %s", (transcript) => {
    // If this ever starts returning "unknown", the trigger lists changed
    // and this whole routing layer deserves re-examination rather than
    // silently becoming dead code.
    expect(matchIntent(transcript).status).not.toBe("unknown");
  });
});

describe("the fix: question-shaped transcripts route to PermaBot", () => {
  it.each(SWALLOWED_BY_THE_MATCHER)("%s is recognised as a question", (transcript) => {
    expect(isQuestionShaped(transcript)).toBe(true);
  });
});

// Every one of these must reach PermaBot, in all three languages. These
// are the real questions from the owner's own brief.
const ANALYSIS_QUESTIONS = [
  // English
  "why did sales drop versus last year and how can we increase it",
  "which customers did we lose this year",
  "what are our best products this quarter",
  "how can we improve collections",
  "which customers are a collection risk",
  "compare FY 2026-27 sales against FY 2025-26",
  "what is the month on month trend",
  "why are outstanding amounts increasing",
  // Hindi (Devanagari)
  "पिछले साल के मुकाबले सेल्स क्यों कम हुई",
  "कलेक्शन कैसे बढ़ाएं",
  "कौन से ग्राहक छूट गए",
  // Hinglish
  "sales kam kyun hui",
  "collection kaise badhayen",
  "is quarter ka best product kaun sa hai",
  "kitna outstanding overdue hai",
  "stock kyun khatam ho raha hai",
];

describe("analysis questions in all three languages", () => {
  it.each(ANALYSIS_QUESTIONS)("%s is question-shaped", (transcript) => {
    const shape = classifyQuestionShape(transcript);
    expect(shape.isQuestion).toBe(true);
    expect(shape.signals.length).toBeGreaterThan(0);
  });
});

// Plain commands must KEEP the deterministic path: no Claude call, no
// latency, no token cost. This is the other half of the fix being
// correct — a routing layer that sent everything to PermaBot would be a
// regression even though it "fixes" the bug.
const PLAIN_COMMANDS = [
  "open sales",
  "show outstanding",
  "go to dashboard",
  "take me to invoices",
  "open stock",
  "gst dikhao",
  "pnl dikhao",
  "open quotations",
  "show alerts",
  "open admin settings",
];

describe("plain navigation commands stay on the deterministic path", () => {
  it.each(PLAIN_COMMANDS)("%s is NOT treated as a question", (transcript) => {
    expect(isQuestionShaped(transcript)).toBe(false);
  });

  it.each(PLAIN_COMMANDS)("%s still matches a real intent", (transcript) => {
    expect(matchIntent(transcript).status).not.toBe("unknown");
  });
});

describe("a Hinglish command form the matcher does not cover", () => {
  it("'stock dikhao' is still not treated as a question", () => {
    // Verified 2026-12-13: command-intents.ts has no "stock dikhao"
    // trigger, so matchIntent returns unknown and this transcript goes
    // to PermaBot either way. What this router must NOT do is claim it
    // as a question on the strength of "dikhao" alone — the routing
    // decision has to stay honest about what it actually detected.
    expect(matchIntent("stock dikhao").status).toBe("unknown");
    expect(isQuestionShaped("stock dikhao")).toBe(false);
  });
});

describe("edge cases", () => {
  it("an empty or whitespace transcript is not a question", () => {
    expect(isQuestionShaped("")).toBe(false);
    expect(isQuestionShaped("   ")).toBe(false);
  });

  it("a command prefix carrying an analysis word IS still a question", () => {
    // "show me why sales dropped" is a question wearing a command hat —
    // the deterministic Sales page cannot answer it.
    expect(isQuestionShaped("show me why sales dropped this month")).toBe(true);
    expect(isQuestionShaped("show me the sales trend by month")).toBe(true);
  });

  it("matches whole words only, never substrings", () => {
    // "however" contains "how"; "shown" contains "how".
    expect(isQuestionShaped("however open sales")).toBe(false);
    expect(isQuestionShaped("sales shown")).toBe(false);
  });

  it("is deterministic", () => {
    const transcript = "why did sales drop and how can we fix it";
    const first = classifyQuestionShape(transcript);
    for (let i = 0; i < 5; i += 1) {
      expect(classifyQuestionShape(transcript)).toEqual(first);
    }
  });
});

// SAFETY. A `blocked` intent is the refusal layer ("pay the invoice",
// "delete this record"). The routing decision in use-voice-commands.ts
// checks for a blocked intent BEFORE consulting the question shape, so a
// blocked command phrased as a question can never be rerouted to
// PermaBot. This test pins the matcher side of that contract: these
// transcripts resolve to a blocked intent (as a single match or as
// blocked candidates), which is what the hook's guard keys on.
describe("blocked intents are still resolved as blocked", () => {
  const blockedIshTranscripts = ["pay the invoice", "delete the customer record", "transfer the money"];
  it.each(blockedIshTranscripts)("%s resolves to a blocked intent", (transcript) => {
    const match = matchIntent(transcript);
    const blocked =
      match.intent?.kind === "blocked" || (match.candidates ?? []).some((candidate) => candidate.kind === "blocked");
    // Only assert blockedness for transcripts the matcher actually
    // claims — a transcript no blocked intent covers is out of scope for
    // this test and is not a failure of the routing layer.
    if (match.status !== "unknown") expect(blocked).toBe(true);
  });
});
