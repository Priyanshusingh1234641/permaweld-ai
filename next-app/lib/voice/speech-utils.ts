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
  const indianCandidates = voices.filter((v) => v.lang.toLowerCase() === "en-in");
  const indian = pickBestNamedVoice(indianCandidates);
  if (indian) return { voice: indian, isIndianEnglish: true, label: `Indian English (${indian.name})` };

  const englishCandidates = voices.filter((v) => v.lang.toLowerCase().startsWith("en"));
  const anyEnglish = pickBestNamedVoice(englishCandidates);
  if (anyEnglish) return { voice: anyEnglish, isIndianEnglish: false, label: `English (${anyEnglish.name})` };

  return { voice: null, isIndianEnglish: false, label: "Default system voice" };
}

// JARVIS Workspace upgrade — originally "a natural, professional Indian
// male voice" preference, by a short list of names known to ship as male
// Indian-language voices (e.g. Windows' "Microsoft Ravi - English
// (India)"). IMPORTANT HONESTY NOTE (unchanged): SpeechSynthesisVoice has
// no standard, structured gender field at all — there is no reliable,
// cross-browser way to ask "is this voice male?"; this was always a
// by-name heuristic, never a guarantee.
//
// Generative JARVIS Voice — reprioritized, not replaced: real reference
// examples for this phase (Edge's "Microsoft Swara Online (Natural)"
// hi-IN, "Microsoft Neerja Online (Natural)" en-IN, Chrome's "Google
// हिन्दी") are female "Natural"/"Online" voices, not male — a gender-first
// heuristic was actively picking the WRONG voice on exactly the platforms
// these examples come from. Quality now wins first (any voice whose name
// contains "Natural" or "Online" — Edge's own marker for its higher-
// quality voice tier), THEN the original male-name hint list as a
// secondary signal, THEN the plain first-available voice for that
// language — never a fabricated "best" voice when neither signal matches
// anything actually installed. A real explicit override is also available
// (see the new voice picker in Settings, components/voice/voice-
// assistant.tsx) for whenever neither heuristic picks what the user
// actually wants.
const KNOWN_MALE_VOICE_NAME_HINTS = ["ravi", "hemant", "prabhat", "madhur", "male"];
const HIGH_QUALITY_VOICE_NAME_HINTS = ["natural", "online"];

function isKnownMaleVoiceName(name: string): boolean {
  const lower = name.toLowerCase();
  // "female"/"woman" contain "male" as a literal substring — checked
  // first so a voice explicitly named e.g. "Hindi Female" is never
  // mistaken for a male-hinted voice merely because of that overlap.
  if (lower.includes("female") || lower.includes("woman")) return false;
  return KNOWN_MALE_VOICE_NAME_HINTS.some((hint) => lower.includes(hint));
}

function isHighQualityVoiceName(name: string): boolean {
  const lower = name.toLowerCase();
  return HIGH_QUALITY_VOICE_NAME_HINTS.some((hint) => lower.includes(hint));
}

// Picks the best honest match from `candidates` (an already language-
// filtered list) using the SAME priority for every language: a genuine
// "Natural"/"Online" quality-marked voice first, then a known-male-named
// voice (kept for continuity with the original heuristic, now secondary),
// then simply the first voice in the list. Returns undefined only when
// `candidates` itself is empty — callers already handle that as "no voice
// of this language installed at all".
function pickBestNamedVoice(candidates: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  return candidates.find((v) => isHighQualityVoiceName(v.name)) ?? candidates.find((v) => isKnownMaleVoiceName(v.name)) ?? candidates[0];
}

// A small, fixed Unicode range check — the Devanagari block (U+0900–U+097F)
// covers Hindi. This inspects the ACTUAL characters in the text; it is not
// a guess and not a translation — it only decides which already-installed
// voice/lang to prefer for reading that exact text aloud.
const DEVANAGARI_RANGE = /[ऀ-ॿ]/g;

export type SpokenLanguage = "hi" | "en";

// Returns "hi" only when a clear majority of the text's letter characters
// are genuinely Devanagari — a mostly-English sentence with one Hindi word
// (or vice versa, common in Hinglish) stays "en" so English pronunciation
// of the surrounding sentence is not sacrificed for one borrowed word.
// Uncertain/mixed text safely falls back to "en" rather than claiming a
// confident Hindi detection it cannot support.
export function detectSpokenLanguage(text: string): SpokenLanguage {
  if (!text) return "en";
  const devanagariCount = (text.match(DEVANAGARI_RANGE) ?? []).length;
  const letterCount = (text.match(/[\p{L}]/gu) ?? []).length;
  if (letterCount === 0) return "en";
  return devanagariCount / letterCount > 0.5 ? "hi" : "en";
}

// Per-utterance voice selection: detects the language of THIS SPECIFIC
// text (never a one-time, mount-level choice) and picks the best honest
// match — a genuine hi-IN voice for Hindi-majority text, a genuine en-IN
// voice for English/Hinglish text, both preferring a "Natural"/"Online"
// quality-marked voice first (see pickBestNamedVoice()'s own comment for
// why this now wins over the original male-name heuristic), and always
// falling back to the exact same honest "no such voice installed"
// behavior pickVoicePreference() already uses rather than fabricating a
// match.
export function pickVoiceForText(voices: SpeechSynthesisVoice[], text: string): VoicePreference & { lang: SpokenLanguage } {
  const lang = detectSpokenLanguage(text);

  if (lang === "hi") {
    const hindiVoices = voices.filter((v) => v.lang.toLowerCase().startsWith("hi"));
    const bestHindi = pickBestNamedVoice(hindiVoices);
    if (bestHindi) return { voice: bestHindi, isIndianEnglish: false, label: `Hindi (${bestHindi.name})`, lang };
    // No Hindi voice installed at all — honestly fall back to the best
    // available English voice rather than claiming Hindi speech occurred.
    return { ...pickVoicePreference(voices), lang: "en" };
  }

  const indianVoices = voices.filter((v) => v.lang.toLowerCase() === "en-in");
  const bestIndian = pickBestNamedVoice(indianVoices);
  if (bestIndian) return { voice: bestIndian, isIndianEnglish: true, label: `Indian English (${bestIndian.name})`, lang };

  return { ...pickVoicePreference(voices), lang };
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

// Phase 89 — defense-in-depth markdown stripping. Claude's system prompt
// already instructs it to avoid markdown entirely for voice answers
// (system_prompt.py's VOICE_CHANNEL_NOTE: "Do not use tables, bullet
// lists, markdown..."), but that instruction is not perfectly reliable in
// practice — a real voice-channel answer has been observed to still
// return a markdown table. This is a second, local safety net, not a
// replacement for that instruction: it only ever removes FORMATTING
// SYNTAX (*, #, |, leading - / * bullets, a pure table separator row) —
// it never drops, rounds, or alters a single real data value. A table row
// keeps every cell's text, just rejoined with ", " instead of "|" so the
// TTS engine gets natural pause points instead of literal pipe characters
// or a run-on jumble.
export function stripMarkdownForSpeech(text: string): string {
  return text
    // A pure separator row ("|---|---|---|", optionally with ":" for
    // alignment) carries zero spoken content — drop the whole line.
    .replace(/^\s*\|[\s:|-]+\|\s*$/gm, "")
    // Any remaining table row: "| a | b | c |" -> "a, b, c" — every real
    // cell value is kept, only the "|" syntax is removed.
    .replace(/^\s*\|(.+)\|\s*$/gm, (_match, inner: string) => inner.split("|").map((cell) => cell.trim()).filter(Boolean).join(", "))
    // Markdown headers ("#", "##", ... at the start of a line) — keep the
    // heading text, drop the hash marks.
    .replace(/^#{1,6}\s+/gm, "")
    // Bold/italic emphasis markers — keep the text, drop the markers.
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/\*(.+?)\*/g, "$1")
    .replace(/_(.+?)_/g, "$1")
    // A leading bullet marker ("- " or "* " at the start of a line).
    .replace(/^\s*[-*]\s+/gm, "")
    // Newlines read as nothing to most TTS engines, running separate
    // lines together with no pause — a natural sentence break instead.
    .replace(/\n+/g, ". ");
}

export function toSpokenText(text: string): string {
  if (!text) return text;
  return stripMarkdownForSpeech(text)
    .replace(RUPEE_AMOUNT, (_match, digits: string) => {
      const parsed = Number(digits.replace(/,/g, ""));
      return Number.isFinite(parsed) ? toSpokenInr(parsed) : "rupees";
    })
    .replace(/%/g, " percent")
    .replace(/&/g, " and ")
    .replace(/\s+/g, " ")
    .trim();
}

// Generative JARVIS Voice — plan decision 2. `speech_text`
// (types/ai-chat.ts's AiChatResult.speech_text, built by agent_core/llm/
// system_prompt.py's DISPLAY/SPEECH structured response) already arrives
// pre-formatted for a TTS engine: genuine Devanagari for Hindi content,
// Indian comma-grouped numerals, no markdown — the system prompt instructs
// all of that directly, so this is a defensive safety net only, not the
// primary formatting step toSpokenText() is for a plain `answer`.
// Deliberately reuses stripMarkdownForSpeech() but skips RUPEE_AMOUNT's
// crore/lakh conversion: speech_text's numbers are already in the comma-
// grouped form Sarvam/browser TTS engines pronounce correctly, and running
// the decimal-crore conversion over them again would conflict with that
// formatting rather than improve it.
export function sanitizeSpeechText(text: string): string {
  if (!text) return text;
  return stripMarkdownForSpeech(text)
    .replace(/%/g, " percent")
    .replace(/&/g, " and ")
    .replace(/\s+/g, " ")
    .trim();
}

function normalizeForEchoComparison(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

// Global JARVIS-style Voice Assistant phase — root-cause investigation
// into "voice commands not producing a spoken response". Continuous
// conversation mode deliberately keeps the mic live WHILE the assistant
// is speaking (barge-in, Phase 62) — but the Web Speech API exposes no
// echo cancellation for that path, so on a real device the SAME
// microphone can pick up the assistant's OWN voice coming out of the
// speakers and misreport it as a new user command, which then cancels
// the in-progress answer (the exact "response pipeline not completing"
// symptom) — confirmed as the most likely real-device explanation after
// live end-to-end testing found no reproducible bug in the recognition
// -> backend -> synthesis pipeline itself (see this phase's report).
// This is a narrow, conservative heuristic — never a replacement for
// real echo cancellation (the API gives no way to add that) — it only
// catches the common case where recognition hears a CONTIGUOUS fragment
// of what is currently being read aloud; a genuinely different
// interruption (even a short one) is never discarded. A transcript
// shorter than the length threshold is never judged as an echo, since
// short genuine interruptions ("stop", "no wait") must always still work.
const MIN_TRANSCRIPT_LENGTH_FOR_ECHO_CHECK = 12;

export function isLikelyOwnVoiceEcho(transcript: string, recentlySpokenText: string | null, minLength: number = MIN_TRANSCRIPT_LENGTH_FOR_ECHO_CHECK): boolean {
  if (!recentlySpokenText) return false;
  const normalizedTranscript = normalizeForEchoComparison(transcript);
  if (normalizedTranscript.length < minLength) return false;
  const normalizedSpoken = normalizeForEchoComparison(recentlySpokenText);
  if (!normalizedSpoken) return false;
  return normalizedSpoken.includes(normalizedTranscript);
}

// ChatGPT-voice-like responsiveness phase — the interim-result counterpart
// of isLikelyOwnVoiceEcho, used to decide whether to interrupt TTS the
// INSTANT real user speech is detected (not waiting for a final result).
// Deliberately a SEPARATE function with an inverted "not enough signal
// yet" default: isLikelyOwnVoiceEcho's short-text fallback is tuned for
// FINAL transcripts, where a false negative (missing a real echo) is
// low-risk and a false positive (swallowing a short genuine command like
// "stop") is not acceptable. Here the opposite is true — every TTS
// utterance's own first couple of words would otherwise look exactly
// like "too short to judge, so it must be genuine", which would make the
// assistant interrupt itself at the start of every single answer. So a
// too-short interim fragment here means "wait for more speech before
// deciding", not "treat as genuine". Both checks share the SAME length
// threshold (passed through to isLikelyOwnVoiceEcho) so the two
// functions' decisions are always consistent once there is enough text
// to judge either way.
const MIN_INTERIM_FRAGMENT_LENGTH = 4;

export function shouldInterruptOnInterimSpeech(interimTranscript: string, recentlySpokenText: string | null): boolean {
  const normalized = normalizeForEchoComparison(interimTranscript);
  if (normalized.length < MIN_INTERIM_FRAGMENT_LENGTH) return false;
  return !isLikelyOwnVoiceEcho(interimTranscript, recentlySpokenText, MIN_INTERIM_FRAGMENT_LENGTH);
}
