import { describe, expect, it } from "vitest";
import { matchIntent, normalizeTranscript } from "@/lib/voice/command-matcher";
import { VOICE_INTENTS } from "@/lib/voice/command-intents";

// normalizeTranscript() was ASCII-only until 2026-12-13: it stripped
// punctuation with `[^\w\s']`, and JavaScript's `\w` is [A-Za-z0-9_], so
// every Devanagari character was deleted outright and a Hindi transcript
// normalized to a single space.
//
// Two groups of tests below, and both matter:
//   1. Devanagari and other non-Latin scripts now survive.
//   2. NOTHING about the existing ASCII intent set changed — that is the
//      actual risk in widening a normalizer that 436 trigger literals
//      and every voice command in the app depend on.

describe("Devanagari survives normalization", () => {
  it("no longer collapses a Hindi sentence to whitespace", () => {
    const hindi = "पिछले साल के मुकाबले सेल्स क्यों कम हुई";
    // The exact bug: this used to be " ".
    expect(normalizeTranscript(hindi)).toBe(hindi);
  });

  it("keeps combining marks (matras), not just base letters", () => {
    // "सेल्स" is स + े + ल + ् + स — the vowel sign and virama are
    // Unicode MARKS, not letters, so \p{M} is what stops the word
    // being mangled into "सलस".
    expect(normalizeTranscript("सेल्स")).toBe("सेल्स");
    expect(normalizeTranscript("कैसे बढ़ाएं")).toBe("कैसे बढ़ाएं");
  });

  it("still strips punctuation around Devanagari", () => {
    expect(normalizeTranscript("सेल्स क्यों कम हुई?")).toBe("सेल्स क्यों कम हुई");
    expect(normalizeTranscript("  क्या  हुआ।  ")).toBe("क्या हुआ");
  });

  it("handles a Hinglish mix of both scripts in one sentence", () => {
    expect(normalizeTranscript("Sales क्यों kam hui?")).toBe("sales क्यों kam hui");
  });
});

describe("existing ASCII behaviour is unchanged", () => {
  it.each([
    ["Open Sales", "open sales"],
    ["  SHOW   Outstanding  ", "show outstanding"],
    ["What's our outstanding?", "what's our outstanding"],
    ["today's business summary!", "today's business summary"],
    ["fast-moving products", "fastmoving products"], // hyphens still stripped
    ["Go to dashboard.", "go to dashboard"],
    ["", ""],
    ["   ", ""],
  ])("normalizeTranscript(%j) === %j", (input, expected) => {
    expect(normalizeTranscript(input)).toBe(expected);
  });

  it("still strips the hyphen, exactly as before — including its known downside", () => {
    // command-intents.ts writes its triggers already-normalized ("fast
    // moving products", no hyphen) because this function removes one.
    expect(normalizeTranscript("show fast-moving products")).toBe("show fastmoving products");
    // PRE-EXISTING LIMITATION, documented rather than changed here.
    // Stripping a hyphen JOINS the words ("fastmoving"), it does not
    // split them, so a spoken "fast-moving products" does NOT match the
    // space-separated trigger. That behaviour is identical before and
    // after the Unicode fix — the old ASCII class removed the hyphen the
    // same way — so it is out of scope for that fix. Turning a hyphen
    // into a space instead would change matching for all 436 triggers
    // and deserves its own decision.
    expect(matchIntent("show fast-moving products").status).toBe("unknown");
    // The un-hyphenated phrasing, which is what the trigger is written
    // for, does match.
    expect(matchIntent("show fast moving products").status).toBe("matched");
  });
});

// The real regression guard. Every trigger in the live intent set must
// still match itself after normalization — if widening the character
// class broke even one, this fails and names it.
describe("every real trigger still matches itself", () => {
  const allTriggers = VOICE_INTENTS.flatMap((intent) => intent.triggers.map((t) => [intent.id, t] as const));

  it("covers the whole trigger set", () => {
    expect(allTriggers.length).toBeGreaterThan(400);
  });

  it("normalizes every trigger to itself (triggers are stored pre-normalized)", () => {
    const changed = allTriggers.filter(([, trigger]) => normalizeTranscript(trigger) !== trigger);
    expect(changed).toEqual([]);
  });

  it("resolves every trigger to a real intent, never unknown", () => {
    const unmatched = allTriggers.filter(([, trigger]) => matchIntent(trigger).status === "unknown");
    expect(unmatched).toEqual([]);
  });
});

describe("matching works on non-Latin input too", () => {
  it("a Devanagari-only transcript no longer normalizes away to nothing", () => {
    // It is still "unknown" to the matcher, because no intent HAS a
    // Devanagari trigger — but it is unknown because nothing matched,
    // not because the text was deleted. That distinction is what lets
    // question-router.ts classify it correctly instead of seeing "".
    const hindi = "कलेक्शन कैसे बढ़ाएं";
    expect(normalizeTranscript(hindi)).not.toBe("");
    expect(matchIntent(hindi).status).toBe("unknown");
  });

  it("an ASCII command still matches even with Devanagari alongside it", () => {
    expect(matchIntent("कृपया open sales").status).toBe("matched");
  });
});
