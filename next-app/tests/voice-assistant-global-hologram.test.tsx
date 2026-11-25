import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { act } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Global JARVIS-style Voice Assistant phase — end-to-end coverage for the
// rewritten VoiceAssistant: one lifted useVoiceConversation() instance
// driving a single, globally-mounted, cinematic AiOrb hologram overlay
// (replacing the old plain Dialog + duplicate useVoiceCommands()/
// useVoiceConversation() pipelines). See tests/use-wake-word.test.ts for
// the isolated-hook-level handoff-race fix and both-phrase-matching
// coverage — these tests exercise the SAME behavior wired all the way
// through the real, globally-mounted component.

let mockPathname = "/dashboard";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => mockPathname,
}));

const WAKE_KEY = "permaweld.voice.wakeWordEnabled";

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
  static get last(): FakeSpeechRecognition | null {
    return FakeSpeechRecognition.instances[FakeSpeechRecognition.instances.length - 1] ?? null;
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
  mockPathname = "/dashboard";
  FakeSpeechRecognition.instances = [];
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  useVoiceStore.setState({ assistantOpen: false, history: [], recognitionOwnerId: null });
  window.localStorage.clear();
  installFakeSpeechRecognition();
  installFakeSpeechSynthesis();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("VoiceAssistant — global visibility across routes", () => {
  it.each(["/stock-intelligence", "/outstanding", "/command-deck", "/approvals"])(
    "the floating button and hologram work identically on %s — never gated by route",
    async (route) => {
      mockPathname = route;
      const { default: userEvent } = await import("@testing-library/user-event");
      const user = userEvent.setup();
      renderAssistant();

      const trigger = screen.getByRole("button", { name: /Ask Permaweld/i });
      expect(trigger).toBeInTheDocument();
      await user.click(trigger);

      expect(await screen.findByRole("button", { name: /Permaweld AI: Idle/ })).toBeInTheDocument();
    }
  );
});

describe("VoiceAssistant — cinematic hologram overlay (replacing the old plain dialog)", () => {
  it("opening the floating button renders the real AiOrb hologram, not a plain icon-only card", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderAssistant();

    await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));

    // The orb's own accessible contract (see tests/ai-orb.test.tsx) —
    // proves the real, shared AiOrb component is what's rendered here,
    // not a bespoke icon.
    expect(screen.getByRole("button", { name: /Permaweld AI: Idle/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start Voice Command" })).not.toBeInTheDocument();
  });
});

describe("VoiceAssistant — second wake phrase ('Wake up Permaweld') end to end", () => {
  it("opens the hologram and starts a normal, visible command turn", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    act(() => wakeInstance.speak("wake up permaweld"));

    await waitFor(() => expect(useVoiceStore.getState().assistantOpen).toBe(true));
    expect(wakeInstance.started).toBe(false);
    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(1));
  });
});

describe("VoiceAssistant — honest state transitions (waking / error)", () => {
  it("shows a distinct 'Waking Up' state the moment a wake phrase matches, before the real mic goes live", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    act(() => wakeInstance.speak("hey permaweld"));

    // Honest transitional state — never claims "Listening" before the
    // real second recognition instance has actually started.
    expect(await screen.findByRole("button", { name: /Permaweld AI: Waking Up/ })).toBeInTheDocument();

    await waitFor(() => expect(screen.getByRole("button", { name: /Permaweld AI: Listening/ })).toBeInTheDocument());
  });

  it("a denied microphone permission shows a clear error state on the orb with a recovery message, never a crash", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderAssistant();

    await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));
    const orb = await screen.findByRole("button", { name: /Permaweld AI: Idle/ });
    await user.click(orb);

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.onerror?.({ error: "not-allowed" }));

    expect(await screen.findByRole("button", { name: /Permaweld AI: Error/ })).toBeInTheDocument();
    expect(screen.getByText(/Microphone access was denied/)).toBeInTheDocument();

    // Recovery action: the orb is clickable again (not permanently stuck).
    const errorOrb = screen.getByRole("button", { name: /Permaweld AI: Error/ });
    expect(errorOrb).not.toBeDisabled();
  });
});

describe("VoiceAssistant — duplicate-session prevention (one coordinated controller)", () => {
  it("a wake-word match followed immediately by a floating-button click never produces two simultaneously-started recognition sessions", async () => {
    window.localStorage.setItem(WAKE_KEY, "true");
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderAssistant();

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const wakeInstance = FakeSpeechRecognition.instances[0];

    // The user also clicks the floating button while the wake-word
    // listener is still passively holding the mic — this must never
    // start a second, concurrent real session alongside it.
    await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));

    const startedCount = () => FakeSpeechRecognition.instances.filter((i) => i.started).length;
    expect(startedCount()).toBeLessThanOrEqual(1);

    act(() => wakeInstance.speak("hey permaweld"));
    await waitFor(() => expect(useVoiceStore.getState().assistantOpen).toBe(true));

    await waitFor(() => expect(startedCount()).toBeLessThanOrEqual(1));
  });
});
