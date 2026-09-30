import { describe, expect, it, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useSpeechSynthesis } from "@/hooks/use-speech-synthesis";
import { DEFAULT_VOICE_RATE, pickVoicePreference, toSpokenDate, toSpokenInr, toSpokenText } from "@/lib/voice/speech-utils";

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

describe("DEFAULT_VOICE_RATE — Phase 52 Section 11: a moderate, documented speed, not the raw engine default", () => {
  it("is a real, finite rate slightly below 1.0 (not fast, not exaggeratedly slow)", () => {
    expect(DEFAULT_VOICE_RATE).toBeGreaterThan(0.7);
    expect(DEFAULT_VOICE_RATE).toBeLessThanOrEqual(1.0);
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
