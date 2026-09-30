// Smart Features Phase 6 — speech helper utilities. Pure functions only;
// no Web Speech API calls live here (those are in the hooks, which need
// component lifecycle to manage listeners/utterances correctly).

export interface VoicePreference {
  voice: SpeechSynthesisVoice | null;
  /** True only when a genuine en-IN voice was found — never claimed otherwise. */
  isIndianEnglish: boolean;
  /** Human-readable label for the settings/status UI — always honest about what's active. */
  label: string;
}

// Prefers a genuine en-IN voice; falls back to any other English voice;
// falls back to the browser/OS default (null) if neither exists. Never
// fabricates "Indian English" when no such voice is actually installed —
// see VOICE_COMMAND_ARCHITECTURE.md's original audit finding that some
// browser/OS combinations ship zero en-IN voices.
export function pickVoicePreference(voices: SpeechSynthesisVoice[]): VoicePreference {
  const indian = voices.find((v) => v.lang.toLowerCase() === "en-in");
  if (indian) return { voice: indian, isIndianEnglish: true, label: `Indian English (${indian.name})` };

  const anyEnglish = voices.find((v) => v.lang.toLowerCase().startsWith("en"));
  if (anyEnglish) return { voice: anyEnglish, isIndianEnglish: false, label: `English (${anyEnglish.name})` };

  return { voice: null, isIndianEnglish: false, label: "Default system voice" };
}

// Phase 27 — a spoken-word date ("4 September 2026"), reusing the same
// en-IN Intl.DateTimeFormat lib/utils/format.ts::formatLongDate() already
// uses, but with `day: "numeric"` instead of `day: "2-digit"` — a
// zero-padded "03" reads aloud as "zero three", which no formatting layer
// should ever hand to a screen reader or TTS engine. Never recomputes the
// date itself, only how the same ISO string already returned by the
// backend is rendered for speech.
export function toSpokenDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "an unknown date";
  const d = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(d.getTime())) return "an unknown date";
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" }).format(d);
}

const CRORE = 1_00_00_000;
const LAKH = 1_00_000;

// A spoken-word rendering of a rupee amount ("1.75 crore rupees"), reusing
// the exact same crore/lakh thresholds next-app/lib/utils/format.ts's
// formatCompactInr() already uses — not a new formatting rule, just a
// words-not-symbols variant for text-to-speech (reading "₹1.75Cr" aloud
// literally would mispronounce the symbol/abbreviation).
export function toSpokenInr(value: number): string {
  if (!Number.isFinite(value)) return "an unknown amount";
  const abs = Math.abs(value);
  const sign = value < 0 ? "negative " : "";
  if (abs >= CRORE) return `${sign}${(abs / CRORE).toFixed(2)} crore rupees`;
  if (abs >= LAKH) return `${sign}${(abs / LAKH).toFixed(2)} lakh rupees`;
  return `${sign}${Math.round(abs).toLocaleString("en-IN")} rupees`;
}

// Phase 52 Section 11/13/14 — "moderate speed, easy to understand" for a
// clear, professional Indian English business assistant. Not 1.0 (many
// TTS engines' default reads a touch quickly for unfamiliar business
// terms/company names); not slow enough to sound unnatural. Exported as a
// constant (not a magic number inside the hook) so it is both documented
// and directly testable.
export const DEFAULT_VOICE_RATE = 0.95;

// Phase 52 Section 13/14 — converts an already-final ANSWER STRING (e.g.
// Claude's own `result.answer`, already grounded and already what's shown
// on screen) into text that reads naturally aloud. This function is used
// ONLY when handing text to speechSynthesis — it never touches what is
// displayed or what is sent back to any API, and it never invents,
// rounds, or drops a number: ₹<digits> amounts are converted through the
// exact same toSpokenInr() lakh/crore thresholds already used elsewhere,
// so "₹2,500,000" and "twenty five lakh rupees" (Section 13's own
// example) are the same real number spoken two different ways, never two
// different numbers. Symbols with no natural spoken form (%, &) are
// swapped for their word.
const RUPEE_AMOUNT = /₹\s?(-?[\d,]+(?:\.\d+)?)/g;

export function toSpokenText(text: string): string {
  if (!text) return text;
  return text
    .replace(RUPEE_AMOUNT, (_match, digits: string) => {
      const parsed = Number(digits.replace(/,/g, ""));
      return Number.isFinite(parsed) ? toSpokenInr(parsed) : "rupees";
    })
    .replace(/%/g, " percent")
    .replace(/&/g, " and ")
    .replace(/\s+/g, " ")
    .trim();
}
