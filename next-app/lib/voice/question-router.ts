// PermaBot analyst mode, 2026-12-13 — THE VOICE BUG FIX.
//
// THE BUG. Typed questions were answered properly and spoken ones were
// not. The cause is not in the speech recognition, the transport, the
// language handling, or the TTS — the transcript was reaching the
// frontend correctly every time. It was in the ROUTING, right here.
//
// use-voice-commands.ts runs every transcript through matchIntent()
// (lib/voice/command-matcher.ts) FIRST, and only a transcript that
// matcher calls "unknown" falls through to PermaBot. That deterministic-
// first design is correct for commands and should stay — "open sales"
// must never cost a Claude call. But the intent trigger lists in
// command-intents.ts contain bare single words: "sales", "stock",
// "reports", "analytics", "invoices", "tender", "visits". The matcher
// matches those as whole words anywhere in the transcript. So:
//
//   "why did sales drop compared to last year and how can we increase it"
//     -> matches the bare trigger "sales"
//     -> intent `sales`, kind "navigation"
//     -> the app navigates to the Sales page and says "Opening Sales..."
//     -> the question is NEVER sent to PermaBot, and never answered.
//
// Measured against the real intent set before this fix, 6 of 12 sample
// analysis questions were swallowed this way — including every phrasing
// of "why did sales drop", in English, Hindi and Hinglish. The text
// panel has no matcher in its path at all, which is exactly why the same
// question typed has always worked.
//
// THE FIX. A question is not a command. This module decides, by the same
// kind of deterministic whole-word matching the matcher itself uses,
// whether a transcript is QUESTION-SHAPED — someone asking something —
// as opposed to an instruction to open a page. When it is, the voice
// hook routes it to PermaBot even though the matcher found an intent.
//
// What is deliberately NOT changed:
//   * Blocked intents still win outright, before this is consulted at
//     all. A safety refusal must never be reinterpreted as a question.
//   * A plain command ("open sales", "show stock", "stock dikhao") still
//     takes the deterministic path, with no Claude call and no latency.
//   * The trigger lists themselves are untouched. Deleting the bare
//     "sales" trigger would break "sales" as a real navigation command,
//     which people do use.
//
// A false positive here costs one read-only PermaBot call that answers
// the question and, as before, can still navigate via its own validated
// ui_action. A false negative is the bug above. The asymmetry is why the
// detectors below are deliberately generous.

// Interrogatives, in the three languages this assistant is actually
// asked in. Hinglish is written as people really type/say it, including
// the common spellings of each word, because an en-IN speech recognizer
// returns Hinglish in Latin script (see resolveVoiceLanguage()'s own note
// in use-voice-commands.ts).
const QUESTION_WORDS = [
  // English
  "why", "how", "what", "which", "who", "whom", "whose", "when", "where",
  "compare", "versus", "vs", "trend", "explain", "reason", "difference",
  "should", "could", "can we", "can i", "do we", "did we", "are we",
  "is there", "are there", "how much", "how many",
  // Hindi (Devanagari)
  "क्यों", "कैसे", "क्या", "कौन", "कितना", "कितनी", "कब", "कहां", "कहाँ", "तुलना",
  // Hinglish (Latin script)
  "kyun", "kyu", "kyon", "kyoon", "kaise", "kaisa", "kaisi", "kya",
  "kaun", "kitna", "kitni", "kitne", "kab", "kahan", "kahaan",
  "batao", "bataiye", "bata", "tulna", "muqable", "mukable",
  "wajah", "karan", "kaaran",
];

// Verbs/nouns that make an utterance a request for ANALYSIS rather than
// for a page. These are the words the backend classifier
// (agent_core/llm/analysis_mode.py) also keys on; kept in step with it
// deliberately, and covered by a test on each side.
const ANALYSIS_WORDS = [
  // English
  "drop", "dropped", "decline", "declined", "fell", "fall", "increase",
  "improve", "grow", "growth", "lost", "losing", "risk", "overdue",
  "breakdown", "analyse", "analyze", "analysis", "suggest", "recommend",
  "performance", "better", "worse", "worst", "best", "top",
  // "trend"/"compare" appear in QUESTION_WORDS too, and belong in both:
  // as an interrogative cue ("what is the trend") and as an analysis
  // request in its own right ("show me the monthly sales trend"). Only
  // membership HERE survives the command-prefix demotion below, which is
  // what makes a "show me the ... trend" phrasing still reach PermaBot.
  "trend", "trends", "trending", "compare", "comparison", "versus",
  // Hindi (Devanagari)
  "बढ़ाएं", "सुधार", "गिरावट", "सुझाव", "नुकसान", "जोखिम",
  // Hinglish (Latin script)
  "badhaye", "badhayen", "badhaen", "badhao", "badhane", "sudhar",
  "girawat", "sujhav", "nuksan", "kam hui", "kam hua", "kam ho",
  "ghat", "behtar", "kharab", "sabse",
];

// Phrases that make an utterance unambiguously a COMMAND to open or run
// something, even when a question word also appears in it. These win
// over the question detection — "show me which products are fast moving"
// is a request for that page, and the deterministic intent for it
// already answers with real data and navigates.
//
// Only leading-position commands count (see the anchored test below): a
// "show" in the middle of a real question ("why did sales drop, show me
// the reasons") must not demote it back to a command.
const COMMAND_PREFIXES = [
  "open", "show", "go to", "take me to", "navigate to", "launch",
  "dikhao", "dikhaiye", "kholo", "khol",
];

// This module deliberately does NOT reuse command-matcher.ts's own
// normalizeTranscript(), and the reason is a real, verified bug there
// rather than a style preference.
//
// That function strips punctuation with `.replace(/[^\w\s']/g, "")`, and
// JavaScript's `\w` is ASCII-only — so it deletes every Devanagari
// character. Measured 2026-12-13:
//
//   normalizeTranscript("पिछले साल के मुकाबले सेल्स क्यों कम हुई")  ===  " "
//
// It has never mattered for the matcher itself: command-intents.ts
// contains zero Devanagari triggers (checked — all its Hindi triggers
// are written in Latin script, "pnl dikhao", "gst batao"), so there was
// never a Devanagari string for it to fail to match. It matters a great
// deal here, because a Hindi question asked in Devanagari is exactly the
// case this router has to catch, and reusing that normalizer would hand
// this function an empty string and silently classify every Hindi
// question as "not a question" — the original bug, in a new place.
//
// So: a Unicode-aware normalizer, using \p{L}/\p{N}/\p{M} with the `u`
// flag to keep letters, digits and combining marks in ANY script while
// dropping the punctuation. The matcher's own normalizer is left alone;
// changing it would alter command matching for every existing intent,
// which is well outside this task.
const NON_WORD_UNICODE = /[^\p{L}\p{N}\p{M}\s']/gu;

function normalizeForQuestionShape(text: string): string {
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

// Devanagari has no ASCII word boundary, so \b is only applied to
// triggers that actually contain ASCII word characters — the same
// distinction agent_core/llm/analysis_mode.py makes server-side, for the
// same reason: a \b between two Devanagari characters never matches.
const ASCII_WORD = /[a-z0-9]/;

function containsWord(transcript: string, word: string): boolean {
  const escaped = escapeRegExp(word);
  const pattern = ASCII_WORD.test(word) ? new RegExp(`\\b${escaped}\\b`) : new RegExp(escaped);
  return pattern.test(transcript);
}

function startsWithCommand(transcript: string): boolean {
  return COMMAND_PREFIXES.some((prefix) => transcript === prefix || transcript.startsWith(`${prefix} `));
}

export interface QuestionShape {
  /** Whether this transcript should go to PermaBot rather than the matcher's intent. */
  isQuestion: boolean;
  /** Why — for the latency/debug console line and for the tests. Never shown to a user. */
  signals: string[];
}

/**
 * Deterministic: the same transcript always produces the same result.
 * Lowercased and stripped of punctuation first — including the question
 * mark, which is why the detection relies on WORDS rather than on "?"
 * (a speech recognizer frequently returns no punctuation at all).
 */
export function classifyQuestionShape(rawTranscript: string): QuestionShape {
  const transcript = normalizeForQuestionShape(rawTranscript);
  if (!transcript) return { isQuestion: false, signals: [] };

  // A leading "open"/"show"/"dikhao" is an instruction about the UI. The
  // one exception is a command phrase that ALSO carries an analysis word
  // ("show me why sales dropped") — that is a question wearing a command
  // hat, and the deterministic page cannot answer it.
  const commandLed = startsWithCommand(transcript);

  const signals: string[] = [];
  if (QUESTION_WORDS.some((word) => containsWord(transcript, word))) signals.push("question-word");
  if (ANALYSIS_WORDS.some((word) => containsWord(transcript, word))) signals.push("analysis-word");

  if (signals.length === 0) return { isQuestion: false, signals: [] };
  if (commandLed && !signals.includes("analysis-word")) {
    return { isQuestion: false, signals: ["command-prefix"] };
  }

  return { isQuestion: true, signals };
}

export function isQuestionShaped(rawTranscript: string): boolean {
  return classifyQuestionShape(rawTranscript).isQuestion;
}
