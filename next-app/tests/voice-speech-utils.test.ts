import { describe, expect, it, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useSpeechSynthesis } from "@/hooks/use-speech-synthesis";
import { DEFAULT_VOICE_RATE, detectSpokenLanguage, isLikelyOwnVoiceEcho, pickVoiceForText, pickVoicePreference, sanitizeSpeechText, shouldInterruptOnInterimSpeech, toSpokenDate, toSpokenInr, toSpokenText } from "@/lib/voice/speech-utils";

// Phase 27 — Indian Clean English Voice Quality Upgrade. Verifies the two
// things Part 11 explicitly calls out that had no coverage yet: the
// en-IN voice preference/fallback logic itself, and natural spoken-date
// formatting. Real browser TTS output is NOT exercised here — see the
// Phase 27 report's "Real browser/audio testing status" section.

function makeVoice(lang: string, name: string): SpeechSynthesisVoice {
  return { lang, name } as SpeechSynthesisVoice;
}

describe("pickVoicePreference — Indian English preferred, honest fallback (Phase 27 Part 2/9)", () => {
  it("prefers a genuine en-IN voice when the runtime provides one", () => {
    const pref = pickVoicePreference([makeVoice("en-US", "US English"), makeVoice("en-IN", "Indian English Female")]);
    expect(pref.isIndianEnglish).toBe(true);
    expect(pref.voice?.lang).toBe("en-IN");
    expect(pref.label).toContain("Indian English");
  });

  it("matches en-IN case-insensitively", () => {
    const pref = pickVoicePreference([makeVoice("EN-in", "Indian")]);
    expect(pref.isIndianEnglish).toBe(true);
  });

  it("falls back to any other English voice when no en-IN voice exists — never fabricates Indian English", () => {
    const pref = pickVoicePreference([makeVoice("en-US", "US English"), makeVoice("fr-FR", "French")]);
    expect(pref.isIndianEnglish).toBe(false);
    expect(pref.voice?.lang).toBe("en-US");
    expect(pref.label).not.toContain("Indian");
  });

  it("falls back to the system default (voice: null) when no English voice exists at all", () => {
    const pref = pickVoicePreference([makeVoice("fr-FR", "French"), makeVoice("de-DE", "German")]);
    expect(pref.isIndianEnglish).toBe(false);
    expect(pref.voice).toBeNull();
    expect(pref.label).toBe("Default system voice");
  });

  it("handles an empty voice list the same honest way", () => {
    const pref = pickVoicePreference([]);
    expect(pref.isIndianEnglish).toBe(false);
    expect(pref.voice).toBeNull();
  });
});

describe("detectSpokenLanguage — JARVIS Workspace upgrade: honest, character-based detection (no translation, no guessing)", () => {
  it("detects a Devanagari-majority sentence as Hindi", () => {
    expect(detectSpokenLanguage("आपका कुल बकाया पच्चीस लाख रुपये है")).toBe("hi");
  });

  it("detects a pure English sentence as English", () => {
    expect(detectSpokenLanguage("Your total outstanding is twenty five lakh rupees.")).toBe("en");
  });

  it("keeps a Hinglish sentence (mostly Latin script, one Hindi word) as English rather than over-claiming Hindi", () => {
    expect(detectSpokenLanguage("ABC Traders ka outstanding kitna hai")).toBe("en");
  });

  it("treats empty or symbol-only text as English rather than guessing", () => {
    expect(detectSpokenLanguage("")).toBe("en");
    expect(detectSpokenLanguage("₹25,000 — 18%")).toBe("en");
  });
});

describe("pickVoiceForText — JARVIS Workspace upgrade: per-utterance language match, honest male-voice heuristic", () => {
  function makeVoice(lang: string, name: string): SpeechSynthesisVoice {
    return { lang, name } as SpeechSynthesisVoice;
  }

  it("picks a genuine hi-IN voice for Hindi-majority text", () => {
    const result = pickVoiceForText([makeVoice("en-IN", "Indian English"), makeVoice("hi-IN", "Hindi Voice")], "आपका कुल बकाया क्या है");
    expect(result.lang).toBe("hi");
    expect(result.voice?.lang).toBe("hi-IN");
  });

  it("prefers a known-male-named Hindi voice over another Hindi voice when both exist", () => {
    const result = pickVoiceForText(
      [makeVoice("hi-IN", "Hindi Female"), makeVoice("hi-IN", "Hemant")],
      "आपका कुल बकाया क्या है"
    );
    expect(result.voice?.name).toBe("Hemant");
  });

  it("falls back to the best available English voice when no Hindi voice is installed at all — never fabricates Hindi speech", () => {
    const result = pickVoiceForText([makeVoice("en-US", "US English")], "आपका कुल बकाया क्या है");
    expect(result.voice?.lang).toBe("en-US");
  });

  it("picks a genuine en-IN voice for English/Hinglish text", () => {
    const result = pickVoiceForText([makeVoice("en-US", "US English"), makeVoice("en-IN", "Indian English")], "ABC Traders ka outstanding kitna hai");
    expect(result.lang).toBe("en");
    expect(result.voice?.lang).toBe("en-IN");
  });

  it("prefers a known-male-named Indian English voice (e.g. the real Windows 'Microsoft Ravi' voice) when present", () => {
    const result = pickVoiceForText([makeVoice("en-IN", "Microsoft Heera - English (India)"), makeVoice("en-IN", "Microsoft Ravi - English (India)")], "What is today's outstanding?");
    expect(result.voice?.name).toBe("Microsoft Ravi - English (India)");
  });

  it("falls back to the existing honest pickVoicePreference behavior when no en-IN voice exists at all", () => {
    const result = pickVoiceForText([makeVoice("en-US", "US English")], "What is today's outstanding?");
    expect(result.voice?.lang).toBe("en-US");
    expect(result.isIndianEnglish).toBe(false);
  });

  it("handles an empty voice list the same honest way as pickVoicePreference", () => {
    const result = pickVoiceForText([], "Hello");
    expect(result.voice).toBeNull();
    expect(result.label).toBe("Default system voice");
  });

  // Generative JARVIS Voice — a "Natural"/"Online" quality-marked voice
  // now wins over the older male-name heuristic (real reference examples
  // for this phase — Edge's "Microsoft Swara Online (Natural)" hi-IN,
  // "Microsoft Neerja Online (Natural)" en-IN — are female, not male; a
  // gender-first heuristic was picking the wrong voice on exactly these
  // platforms).
  it("prefers a 'Natural'/'Online' named Hindi voice over a known-male-named one", () => {
    const result = pickVoiceForText(
      [makeVoice("hi-IN", "Hemant"), makeVoice("hi-IN", "Microsoft Swara Online (Natural) - Hindi (India)")],
      "आपका कुल बकाया क्या है"
    );
    expect(result.voice?.name).toBe("Microsoft Swara Online (Natural) - Hindi (India)");
  });

  it("prefers a 'Natural'/'Online' named Indian English voice over the known-male-named 'Ravi' voice", () => {
    const result = pickVoiceForText(
      [makeVoice("en-IN", "Microsoft Ravi - English (India)"), makeVoice("en-IN", "Microsoft Neerja Online (Natural) - English (India)")],
      "What is today's outstanding?"
    );
    expect(result.voice?.name).toBe("Microsoft Neerja Online (Natural) - English (India)");
  });

  it("still falls back to the male-name hint when no Natural/Online voice is installed — the original heuristic is kept, not dropped", () => {
    const result = pickVoiceForText([makeVoice("hi-IN", "Hindi Female"), makeVoice("hi-IN", "Hemant")], "आपका कुल बकाया क्या है");
    expect(result.voice?.name).toBe("Hemant");
  });
});

describe("sanitizeSpeechText — Generative JARVIS Voice: lightweight safety net for Claude's own pre-formatted speech_text", () => {
  it("strips markdown the same way toSpokenText does", () => {
    expect(sanitizeSpeechText("**Outstanding** is high")).toBe("Outstanding is high");
    expect(sanitizeSpeechText("# Heading\nBody")).toBe("Heading. Body");
  });

  it("converts % and & to words, same as toSpokenText", () => {
    expect(sanitizeSpeechText("50% growth & rising")).toBe("50 percent growth and rising");
  });

  it("does NOT re-convert a ₹ amount — speech_text already arrives in Indian comma-grouped digit form, which this must not override", () => {
    expect(sanitizeSpeechText("Outstanding is ₹1,75,000")).toBe("Outstanding is ₹1,75,000");
  });

  it("leaves genuine Devanagari content untouched", () => {
    expect(sanitizeSpeechText("आउटस्टैंडिंग 1,75,000 रुपये है।")).toBe("आउटस्टैंडिंग 1,75,000 रुपये है।");
  });

  it("handles empty input the same honest way as toSpokenText", () => {
    expect(sanitizeSpeechText("")).toBe("");
  });
});

describe("toSpokenDate — natural Indian-English spoken dates, never a raw ISO string (Phase 27 Part 4)", () => {
  it("renders 'D Month YYYY' without zero-padding the day", () => {
    expect(toSpokenDate("2026-09-04")).toBe("4 September 2026");
    expect(toSpokenDate("2026-09-14")).toBe("14 September 2026");
  });

  it("handles missing/invalid input honestly instead of guessing a date", () => {
    expect(toSpokenDate(null)).toBe("an unknown date");
    expect(toSpokenDate(undefined)).toBe("an unknown date");
    expect(toSpokenDate("not-a-date")).toBe("an unknown date");
  });
});

describe("toSpokenText — Phase 52 Section 13/14: only affects speech, never invents or drops a number", () => {
  it("converts a ₹ amount to the same real number, spoken naturally, via the existing toSpokenInr thresholds", () => {
    expect(toSpokenText("Outstanding is ₹25,00,000 for this customer.")).toBe(`Outstanding is ${toSpokenInr(2500000)} for this customer.`);
  });

  it("converts a small ₹ amount below the lakh threshold the same way toSpokenInr already does", () => {
    expect(toSpokenText("Amount due: ₹25,000")).toBe(`Amount due: ${toSpokenInr(25000)}`);
  });

  it("replaces % with the word 'percent', never leaving the raw symbol for the TTS engine", () => {
    expect(toSpokenText("Growth is 18% higher than last month.")).toBe("Growth is 18 percent higher than last month.");
  });

  it("replaces & with the word 'and'", () => {
    expect(toSpokenText("Sales & Outstanding")).toBe("Sales and Outstanding");
  });

  it("leaves plain text with no symbols completely unchanged", () => {
    expect(toSpokenText("Demo Customer 41 has no active alerts.")).toBe("Demo Customer 41 has no active alerts.");
  });

  it("handles multiple symbols in the same sentence together", () => {
    const result = toSpokenText("₹1,00,000 outstanding, up 5% this month, for Sales & Marketing.");
    expect(result).not.toMatch(/[₹%&]/);
    expect(result).toContain("percent");
    expect(result).toContain("and Marketing");
  });

  it("handles empty/falsy input safely", () => {
    expect(toSpokenText("")).toBe("");
  });
});

describe("toSpokenText — Phase 89: markdown stripping (defense in depth for a voice answer that still contains markdown)", () => {
  it("strips bold markers but keeps the real text inside them", () => {
    expect(toSpokenText("**Total Outstanding:** ₹20,815.00")).toBe(`Total Outstanding: ${toSpokenInr(20815)}`);
  });

  it("strips italic markers (single * and _) but keeps the text", () => {
    expect(toSpokenText("*Sigachi Industries* has no overdue amount")).toBe("Sigachi Industries has no overdue amount");
    expect(toSpokenText("_Sigachi Industries_ has no overdue amount")).toBe("Sigachi Industries has no overdue amount");
  });

  it("strips markdown headers but keeps the heading text", () => {
    expect(toSpokenText("## Sales Summary")).toBe("Sales Summary");
    expect(toSpokenText("# Sales Summary")).toBe("Sales Summary");
  });

  it("strips a leading bullet marker but keeps the item text", () => {
    expect(toSpokenText("- Total recorded sales: ₹18,000")).toBe(`Total recorded sales: ${toSpokenInr(18000)}`);
  });

  it("removes a pure markdown table separator row entirely", () => {
    const result = toSpokenText("| Date | Amount |\n|---|---|\n| 2026-05-20 | ₹18,000 |");
    expect(result).not.toContain("---");
    expect(result).not.toMatch(/\|/);
  });

  it("converts a markdown table row into a comma-separated phrase, keeping every real cell value", () => {
    const result = toSpokenText("| Date | Reference | Amount |\n|---|---|---|\n| 2026-05-20 | PMB/26-27/CM-024 | ₹18,000 |");
    expect(result).toContain("Date, Reference, Amount");
    expect(result).toContain("2026-05-20, PMB/26-27/CM-024");
    expect(result).toContain(toSpokenInr(18000));
  });

  it("collapses newlines into a natural sentence break instead of running lines together with no pause", () => {
    const result = toSpokenText("First line.\nSecond line.");
    expect(result).toBe("First line.. Second line.");
  });

  it("handles a real multi-section answer (bold headers + bullets + a table) end to end, never dropping a figure", () => {
    const answer =
      "**Sales Summary**\n- Total recorded sales: ₹34,640 across 2 transactions\n\n**Transaction Details**\n| Date | Product | Amount |\n|---|---|---|\n| 2026-05-20 | Omega 99 | ₹18,000 |";
    const result = toSpokenText(answer);
    expect(result).not.toMatch(/[*#|]/);
    expect(result).toContain(toSpokenInr(34640));
    expect(result).toContain(toSpokenInr(18000));
    expect(result).toContain("Omega 99");
  });

  it("plain prose with no markdown at all is completely unaffected", () => {
    expect(toSpokenText("Demo Customer 41 has no active alerts.")).toBe("Demo Customer 41 has no active alerts.");
  });
});

describe("DEFAULT_VOICE_RATE — Phase 52 Section 11: a moderate, documented speed, not the raw engine default", () => {
  it("is a real, finite rate slightly below 1.0 (not fast, not exaggeratedly slow)", () => {
    expect(DEFAULT_VOICE_RATE).toBeGreaterThan(0.7);
    expect(DEFAULT_VOICE_RATE).toBeLessThanOrEqual(1.0);
  });
});

describe("isLikelyOwnVoiceEcho — Global JARVIS-style assistant: guards continuous mode's barge-in against the mic hearing the assistant's own voice", () => {
  it("flags a transcript that is a contiguous fragment of what is currently being spoken", () => {
    expect(isLikelyOwnVoiceEcho("being read aloud right now", "First answer, fairly long, being read aloud right now.")).toBe(true);
  });

  it("is case-insensitive and tolerant of punctuation differences", () => {
    expect(isLikelyOwnVoiceEcho("BEING read ALOUD right now", "First answer, fairly long, being read aloud right now.")).toBe(true);
  });

  it("never flags a genuinely different interruption, even a long one", () => {
    expect(isLikelyOwnVoiceEcho("wait, stop, I have a different question", "First answer, fairly long, being read aloud right now.")).toBe(false);
  });

  it("never flags a short genuine interruption ('stop') regardless of any coincidental overlap", () => {
    expect(isLikelyOwnVoiceEcho("stop", "Please stop and wait a moment, this is a long answer.")).toBe(false);
  });

  it("returns false when nothing was recently spoken (no recentlySpokenText)", () => {
    expect(isLikelyOwnVoiceEcho("being read aloud right now", null)).toBe(false);
  });

  it("returns false when the transcript does not overlap with the spoken text at all", () => {
    expect(isLikelyOwnVoiceEcho("show me the outstanding report please", "The weather today is nice.")).toBe(false);
  });
});

describe("shouldInterruptOnInterimSpeech — ChatGPT-voice-like responsiveness: the interim-result counterpart used to interrupt TTS the instant real speech is detected", () => {
  it("does NOT interrupt on a short fragment of the assistant's own in-progress answer (even below isLikelyOwnVoiceEcho's final-result threshold)", () => {
    // "being read" is only 10 normalized chars — below isLikelyOwnVoiceEcho's
    // default 12-char minimum, but this function uses its own, lower,
    // internally-consistent threshold (4) so short interim fragments of a
    // real echo are still correctly recognized as such.
    expect(shouldInterruptOnInterimSpeech("being read", "First answer, fairly long, being read aloud right now.")).toBe(false);
  });

  it("does NOT interrupt while the growing echo fragment keeps matching", () => {
    const spoken = "First answer, fairly long, being read aloud right now.";
    expect(shouldInterruptOnInterimSpeech("first", spoken)).toBe(false);
    expect(shouldInterruptOnInterimSpeech("first answer", spoken)).toBe(false);
    expect(shouldInterruptOnInterimSpeech("first answer fairly long", spoken)).toBe(false);
  });

  it("DOES interrupt on a genuinely different interim fragment, even a short one", () => {
    expect(shouldInterruptOnInterimSpeech("wait stop", "First answer, fairly long, being read aloud right now.")).toBe(true);
  });

  it("waits (does not yet interrupt) on a VERY short fragment that gives no real signal either way", () => {
    expect(shouldInterruptOnInterimSpeech("th", "First answer, fairly long, being read aloud right now.")).toBe(false);
  });

  it("treats a real fragment as genuine speech when there is no recently-spoken text to compare against", () => {
    expect(shouldInterruptOnInterimSpeech("show me outstanding", null)).toBe(true);
  });
});

describe("useSpeechSynthesis — isSpeaking reflects the real utterance lifecycle, not a guess (Phase 27 Part 8)", () => {
  let utteranceInstances: Array<{ onstart: (() => void) | null; onend: (() => void) | null; onerror: (() => void) | null; rate: number }>;

  beforeEach(() => {
    utteranceInstances = [];
    class FakeUtterance {
      lang = "";
      voice: SpeechSynthesisVoice | null = null;
      rate = 1;
      onstart: (() => void) | null = null;
      onend: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(public text: string) {
        utteranceInstances.push(this);
      }
    }
    (globalThis as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = FakeUtterance;
    (window as unknown as { speechSynthesis: unknown }).speechSynthesis = {
      getVoices: () => [],
      speak: (u: { onstart: (() => void) | null }) => u.onstart?.(),
      cancel: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
    };
  });

  afterEach(() => {
    delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis;
    delete (globalThis as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance;
  });

  it("Phase 52 Section 11/12 — applies DEFAULT_VOICE_RATE to every utterance, a real documented config, not the engine's raw default", () => {
    const { result, unmount } = renderHook(() => useSpeechSynthesis());
    act(() => {
      result.current.speak("Outstanding for this customer is twenty five lakh rupees.");
    });
    expect(utteranceInstances[0].rate).toBe(DEFAULT_VOICE_RATE);
    unmount();
  });

  it("turns on once the utterance actually starts and off once it ends", () => {
    const { result, unmount } = renderHook(() => useSpeechSynthesis());
    expect(result.current.isSpeaking).toBe(false);

    act(() => {
      result.current.speak("Your total outstanding is 1.75 crore rupees.");
    });
    expect(result.current.isSpeaking).toBe(true);

    act(() => {
      utteranceInstances[0].onend?.();
    });
    expect(result.current.isSpeaking).toBe(false);
    unmount(); // before afterEach tears down the speechSynthesis stub
  });

  it("turns off on a synthesis error rather than getting stuck 'speaking' forever", () => {
    const { result, unmount } = renderHook(() => useSpeechSynthesis());
    act(() => {
      result.current.speak("Stock data is not available right now.");
    });
    expect(result.current.isSpeaking).toBe(true);

    act(() => {
      utteranceInstances[0].onerror?.();
    });
    expect(result.current.isSpeaking).toBe(false);
    unmount();
  });

  it("cancel() immediately clears isSpeaking", () => {
    const { result, unmount } = renderHook(() => useSpeechSynthesis());
    act(() => {
      result.current.speak("Three customers need follow-up today.");
    });
    expect(result.current.isSpeaking).toBe(true);

    act(() => {
      result.current.cancel();
    });
    expect(result.current.isSpeaking).toBe(false);
    unmount();
  });
});
