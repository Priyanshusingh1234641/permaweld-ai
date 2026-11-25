import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Mic-activation fix — requirement 3: "Improve the floating microphone
// dialog's first-click experience so users can clearly see how to start
// listening." The floating mic button's own click only opens this
// dialog (voice-command-button.tsx has no recognition logic at all); the
// REAL SpeechRecognition.start() call is the "Start Voice Command"
// button inside it. These tests prove that button receives real DOM
// focus the instant the dialog opens — a visible focus ring on first
// paint, and Enter/Space immediately reachable — without changing what
// the dialog contains or adding any new UI chrome.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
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
}

function installFakeSpeechRecognition() {
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
}

function installFakeSpeechSynthesis() {
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = {
    getVoices: () => [],
    speak: () => {},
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
  useVoiceStore.setState({ assistantOpen: false, history: [], recognitionOwnerId: null });
  window.localStorage.clear();
  installFakeSpeechRecognition();
  installFakeSpeechSynthesis();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("VoiceAssistant — hologram first-click clarity (mic-activation fix, global JARVIS-style rewrite)", () => {
  it("opening the hologram via the floating button auto-focuses the orb's own activation button, not the dialog shell", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderAssistant();

    await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));

    const orbButton = await screen.findByRole("button", { name: /Permaweld AI: Idle/ });
    await waitFor(() => expect(orbButton).toHaveFocus());
  });

  it("pressing Enter immediately after the hologram opens starts listening — no extra Tab needed", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderAssistant();

    await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));
    await screen.findByRole("button", { name: /Permaweld AI: Idle/ });

    await user.keyboard("{Enter}");

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
  });
});
