import { VOICE_INTENTS } from "./command-intents";
import type { VoiceIntent, VoiceMatch } from "@/types/voice";

// Smart Features Phase 6 — deterministic intent matcher. No LLM, no
// fuzzy/semantic model: every match is a literal, case-insensitive,
// whole-word-or-phrase containment check against the fixed trigger lists
// in command-intents.ts. Given the exact same transcript, this always
// returns the exact same result.
//
// Matching rule: for each intent, find its LONGEST matching trigger
// phrase (a trigger "matches" if it appears in the transcript as a whole
// word/phrase — regex word-boundaries, not naive substring, so "repay"
// never matches the "pay" trigger). The intent(s) with the single longest
// match across the whole intent set win. If exactly one intent has the
// longest match, it wins outright — this is what lets a more specific
// phrase ("tally sync") beat a more generic one ("tally") for the same
// transcript without a fabricated ambiguity. If two or more DIFFERENT
// intents tie at the same longest length, the result is genuinely
// ambiguous and is never resolved by guessing.
// Unicode-aware since 2026-12-13. This previously stripped punctuation
// with `[^\w\s']`, and JavaScript's `\w` is ASCII-only — so it deleted
// every Devanagari character, and a Hindi transcript normalized to a
// single space:
//
//   normalizeTranscript("पिछले साल के मुकाबले सेल्स क्यों कम हुई")  ===  " "
//
// It had never surfaced, because all 436 trigger literals in
// command-intents.ts are plain ASCII (its Hindi triggers are written in
// Latin script — "pnl dikhao", "gst batao"), so there was no Devanagari
// string for the matcher to fail to match. It became a real bug the
// moment anything else wanted to read a normalized transcript: the voice
// question-router had to carry its own duplicate normalizer to avoid it.
//
// `\p{L}\p{N}\p{M}` with the `u` flag keeps letters, digits and combining
// marks in ANY script — Devanagari matras are combining marks, so `\p{M}`
// is what stops "सेल्स" losing its vowel signs — while still dropping the
// punctuation the matcher relies on being gone.
//
// Verified safe for the existing intent set rather than assumed. The old
// `\w` also kept `_`, which this drops: no trigger contains one (the
// underscores in that file are intent IDs, not triggers). Hyphens are
// still stripped, which command-intents.ts explicitly depends on ("fast
// moving products" is written without one for this reason). The
// apostrophe is still kept explicitly — 5 real triggers need it
// ("what's our outstanding", "today's business summary").
const NON_WORD_UNICODE = /[^\p{L}\p{N}\p{M}\s']/gu;

export function normalizeTranscript(text: string): string {
  return (text || "")
    .toLowerCase()
    .trim()
    .replace(NON_WORD_UNICODE, "")
    .replace(/\s+/g, " ")
    .trim();
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function triggerMatchLength(transcript: string, trigger: string): number | null {
  const pattern = new RegExp(`\\b${escapeRegExp(trigger)}\\b`, "i");
  return pattern.test(transcript) ? trigger.length : null;
}

interface ScoredIntent {
  intent: VoiceIntent;
  length: number;
}

function bestMatchesFor(transcript: string, intents: VoiceIntent[]): ScoredIntent[] {
  const scored: ScoredIntent[] = [];
  for (const intent of intents) {
    let best = 0;
    for (const trigger of intent.triggers) {
      const length = triggerMatchLength(transcript, trigger);
      if (length !== null && length > best) best = length;
    }
    if (best > 0) scored.push({ intent, length: best });
  }
  return scored;
}

function pickResult(scored: ScoredIntent[]): VoiceMatch {
  if (scored.length === 0) return { status: "unknown" };
  const maxLength = Math.max(...scored.map((s) => s.length));
  const winners = scored.filter((s) => s.length === maxLength);
  if (winners.length === 1) return { status: "matched", intent: winners[0].intent };
  return { status: "ambiguous", candidates: winners.map((w) => w.intent) };
}

export function matchIntent(rawTranscript: string, intents: VoiceIntent[] = VOICE_INTENTS): VoiceMatch {
  const transcript = normalizeTranscript(rawTranscript);
  if (!transcript) return { status: "unknown" };

  // Blocked intents are checked first and independently — safety must
  // never lose a tie-break to an unrelated navigation/query intent, and a
  // command that is unambiguously "pay the invoice" must never fall
  // through to "unknown" just because no non-blocked intent also matched.
  const blocked = bestMatchesFor(transcript, intents.filter((i) => i.kind === "blocked"));
  if (blocked.length > 0) return pickResult(blocked);

  const others = bestMatchesFor(transcript, intents.filter((i) => i.kind !== "blocked"));
  return pickResult(others);
}
