import { describe, expect, it, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";

// JARVIS Workspace upgrade — voiceVolume is a real control (wired to the
// native SpeechSynthesisUtterance.volume property in
// hooks/use-speech-synthesis.ts), persisted exactly like this file's
// three pre-existing boolean preferences. These tests cover only the
// NEW preference; the existing boolean preferences already have their
// own coverage elsewhere in this suite (wake-word/voice-response tests).

const VOLUME_KEY = "permaweld.voice.volume";

beforeEach(() => {
  window.localStorage.clear();
});

describe("useVoicePreferences — voiceVolume", () => {
  it("defaults to full volume (1) when nothing was ever persisted", () => {
    const { result } = renderHook(() => useVoicePreferences());
    expect(result.current.voiceVolume).toBe(1);
  });

  it("persists a new volume to localStorage and reflects it immediately", () => {
    const { result } = renderHook(() => useVoicePreferences());
    act(() => result.current.setVoiceVolume(0.4));
    expect(result.current.voiceVolume).toBe(0.4);
    expect(window.localStorage.getItem(VOLUME_KEY)).toBe("0.4");
  });

  it("reads a previously persisted volume back on a fresh mount", () => {
    window.localStorage.setItem(VOLUME_KEY, "0.7");
    const { result } = renderHook(() => useVoicePreferences());
    expect(result.current.voiceVolume).toBe(0.7);
  });

  it("clamps an out-of-range value to [0, 1] rather than storing or returning an invalid volume", () => {
    const { result } = renderHook(() => useVoicePreferences());
    act(() => result.current.setVoiceVolume(1.8));
    expect(result.current.voiceVolume).toBe(1);
    act(() => result.current.setVoiceVolume(-0.5));
    expect(result.current.voiceVolume).toBe(0);
  });

  it("falls back to the default when a corrupted non-numeric value is stored", () => {
    window.localStorage.setItem(VOLUME_KEY, "not-a-number");
    const { result } = renderHook(() => useVoicePreferences());
    expect(result.current.voiceVolume).toBe(1);
  });
});
