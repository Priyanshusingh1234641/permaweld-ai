import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import * as voiceTtsApi from "@/lib/api/voice-tts";
import type { SpeechRecognitionLike } from "@/types/voice";

// Voice Phase 4 (master task Part 7) — the Settings panel's Sarvam
// engine toggle + speaker/pace picker (plan §4b: "the Settings picker
// plays a short sample before committing... Sarvam voices need a real
// TTS call to preview"). No real network call — synthesizeSpeech() is
// mocked; no real audio playback — jsdom has no audio decoder, so
// window.Audio is a controllable fake.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/dashboard",
}));

class FakeSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onend: (() => void) | null = null;
  start() {
    this.onstart?.();
  }
  stop() {
    this.onend?.();
  }
}

class FakeAudio {
  static instances: FakeAudio[] = [];
  constructor(public src: string) {
    FakeAudio.instances.push(this);
  }
  play() {
    return Promise.resolve();
  }
}

function installFakes() {
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = {
    getVoices: () => [],
    speaking: false,
    speak: () => {},
    cancel: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  FakeAudio.instances = [];
  (globalThis as unknown as { Audio: unknown }).Audio = FakeAudio;
}

function renderAssistant() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client: queryClient }, React.createElement(VoiceAssistant)));
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  useVoiceStore.setState({ assistantOpen: false, history: [], recognitionOwnerId: null, ttsEngine: "browser" });
  window.localStorage.clear();
  installFakes();
});

afterEach(() => {
  vi.restoreAllMocks();
});

async function openSettingsAndEnableSarvam() {
  const { default: userEvent } = await import("@testing-library/user-event");
  const user = userEvent.setup();
  renderAssistant();
  await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));
  await screen.findByRole("button", { name: /Permaweld AI: Idle/ });
  // MASTER TASK v2, Part D.3 — Settings is now a gear-icon sub-view, not
  // an always-open inline disclosure.
  await user.click(screen.getByRole("button", { name: /^Settings$/i }));
  const toggle = screen.getByRole("switch", { name: /Use Sarvam AI voices/i });
  await user.click(toggle);
  return user;
}

describe("VoiceAssistant Settings — Sarvam voice picker (Voice Phase 4)", () => {
  it("the Sarvam picker only appears once the engine toggle is on", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderAssistant();
    await user.click(screen.getByRole("button", { name: /Ask Permaweld/i }));
    await screen.findByRole("button", { name: /Permaweld AI: Idle/ });
    // MASTER TASK v2, Part D.3 — Settings is now a gear-icon sub-view.
    await user.click(screen.getByRole("button", { name: /^Settings$/i }));

    expect(screen.queryByText("Sarvam voices")).not.toBeInTheDocument();

    await user.click(screen.getByRole("switch", { name: /Use Sarvam AI voices/i }));
    expect(await screen.findByText("Sarvam voices")).toBeInTheDocument();
  });

  it("playing a sample on success calls synthesizeSpeech with the picked speaker and plays the returned audio", async () => {
    const spy = vi
      .spyOn(voiceTtsApi, "synthesizeSpeech")
      .mockResolvedValue({ unavailable: false, reason: null, audio_base64: "QUJD", content_type: "audio/wav" });
    const user = await openSettingsAndEnableSarvam();

    const englishSelect = screen.getByRole("combobox", { name: /English Sarvam voice/i });
    await user.selectOptions(englishSelect, "ishita_en_customer");

    const playButtons = screen.getAllByRole("button", { name: /Play sample/i });
    await user.click(playButtons[0]); // English row is first

    await waitFor(() => expect(spy).toHaveBeenCalledWith(expect.objectContaining({ languageCode: "en-IN", speaker: "ishita_en_customer" })));
    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1));
    expect(FakeAudio.instances[0].src).toBe("data:audio/wav;base64,QUJD");
  });

  it("shows an honest error message when the sample preview is unavailable, never a silent failure", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({ unavailable: true, reason: "no_key", audio_base64: null, content_type: null });
    const user = await openSettingsAndEnableSarvam();

    const playButtons = screen.getAllByRole("button", { name: /Play sample/i });
    await user.click(playButtons[0]);

    expect(await screen.findByText(/not configured yet/i)).toBeInTheDocument();
    expect(FakeAudio.instances).toHaveLength(0);
  });

  it("the pace slider persists to the shared voice store", async () => {
    await openSettingsAndEnableSarvam();
    const slider = screen.getByRole("slider", { name: /Sarvam speaking pace/i });
    fireEvent.change(slider, { target: { value: "1.5" } });
    await waitFor(() => expect(useVoiceStore.getState().sarvamPace).toBe(1.5));
  });
});
