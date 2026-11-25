import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { act } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Phase 89 — end-to-end wiring: a real wake-phrase match (simulated via
// the fake recognition harness) must open the SAME dialog the floating
// mic button opens and start a normal, visible listening turn — through
// the unchanged useVoiceCommands() pipeline, never a second decision-
// making path. Also proves the explicit-opt-in default: with the
// preference untouched (default OFF), the microphone is never activated
// at all on mount.

const WAKE_KEY = "permaweld.voice.wakeWordEnabled";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  // Phase 90 — use-voice-commands.ts now also reads usePathname() to send
  // screen context alongside every askBusinessAi() call.
  usePathname: () => "/dashboard",
}));

class FakeSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null = null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null = null;
  onend: (() => void) | null = null;
  static instances: FakeSpeechRecognition[] = [];
  started = false;

  constructor() {
    FakeSpeechRecognition.instances.push(this);
  }
  start() {
    this.started = true;
    this.onstart?.();
  }
  stop() {
    this.started = false;
    this.onend?.();
  }
  speak(transcript: string) {
    this.onresult?.({ results: [[{ transcript }]] });
  }
}

function installFakeSpeechRecognition() {
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
}

function installFakeSpeechSynthesis() {
  class FakeUtterance {
    lang = "";
    voice: SpeechSynthesisVoice | null = null;
    rate = 1;
    onstart: (() => void) | null = null;
    onend: (() => void) | null = null;
    onerror: (() => void) | null = null;
    constructor(public text: string) {}
  }
  (globalThis as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = FakeUtterance;
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = {
    getVoices: () => [],
    speak: (u: FakeUtterance) => {
      u.onstart?.();
      u.onend?.();
    },
    cancel: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
}

function renderAssistant() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client: queryClient }, React.createElement(VoiceAssistant)));
}

beforeEach(() => {
  FakeSpeechRecognition.instances = [];
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  useVoiceStore.setState({ assistantOpen: false, history: [] });
  window.localStorage.clear();
  installFakeSpeechRecognition();
  installFakeSpeechSynthesis();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("VoiceAssistant — wake word, explicit opt-in default", () => {
  it("never activates the microphone on mount when the preference was never turned on", async () => {
    renderAssistant();

    await new Promise((r) => setTimeout(r, 700));
    expect(FakeSpeechRecognition.instances.length).toBe(0);
    expect(useVoiceStore.getState().assistantOpen).toBe(false);
  });
});

describe("VoiceAssistant — wake word, enabled via preference", () => {
  it("starts passive listening on mount when the user previously opted in, and stays suspended while the dialog is open", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    useVoiceStore.setState({ assistantOpen: true, history: [] }); // dialog already open

    renderAssistant();

    await new Promise((r) => setTimeout(r, 700));
    // Suspended because the dialog is open — never starts listening.
    expect(FakeSpeechRecognition.instances.length).toBe(0);
  });

  it("a real wake-phrase match ('hey permaweld') opens the dialog and starts a normal, visible command turn", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    act(() => wakeInstance.speak("hey permaweld"));

    // Dialog opens — the same global store the floating button itself uses.
    await waitFor(() => expect(useVoiceStore.getState().assistantOpen).toBe(true));
    // The wake-word instance stopped itself before handing off.
    expect(wakeInstance.started).toBe(false);
    // A SECOND, real recognition session starts for the actual command —
    // the normal useVoiceCommands().startListening() path, unchanged.
    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(1));
  });

  it("a non-wake transcript never opens the dialog", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    act(() => wakeInstance.speak("what time is it"));

    await new Promise((r) => setTimeout(r, 300));
    expect(useVoiceStore.getState().assistantOpen).toBe(false);
  });

  // "Hey Permaweld" is now the ONLY active wake phrase — these two
  // retired placeholder phrases must no longer open the dialog at all,
  // end-to-end through the real VoiceAssistant wiring (not just at the
  // isolated hook level, see tests/use-wake-word.test.ts for that).
  it("the retired 'hey jarvis' phrase no longer opens the dialog", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    act(() => wakeInstance.speak("hey jarvis"));

    await new Promise((r) => setTimeout(r, 300));
    expect(useVoiceStore.getState().assistantOpen).toBe(false);
    expect(wakeInstance.started).toBe(true); // kept listening, never treated as a match
  });

  it("the retired 'ok jarvis' phrase no longer opens the dialog", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    act(() => wakeInstance.speak("ok jarvis"));

    await new Promise((r) => setTimeout(r, 300));
    expect(useVoiceStore.getState().assistantOpen).toBe(false);
    expect(wakeInstance.started).toBe(true);
  });
});

describe("VoiceAssistant — volume control (JARVIS Workspace upgrade)", () => {
  it("is a real, functional control wired to the persisted voice-volume preference", async () => {
    useVoiceStore.setState({ assistantOpen: true, history: [] }); // dialog open so its contents render
    renderAssistant();

    // MASTER TASK v2, Part D.3 — Settings is now a gear-icon sub-view.
    fireEvent.click(await screen.findByRole("button", { name: /^Settings$/i }));

    const slider = await screen.findByRole("slider", { name: "Voice response volume" });
    expect(slider).toHaveValue("1"); // default full volume

    fireEvent.change(slider, { target: { value: "0.3" } });

    await waitFor(() => expect(window.localStorage.getItem("permaweld.voice.volume")).toBe("0.3"));
  });
});
