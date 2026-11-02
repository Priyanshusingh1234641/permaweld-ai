import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { VoiceConversationPanel } from "@/components/voice/voice-conversation-panel";
import * as useVoiceConversationModule from "@/hooks/use-voice-conversation";
import type { VoiceCommandResult } from "@/types/voice";
import type { AiChatResult, UiAction } from "@/types/ai-chat";

// Phase 75 — Continuous Conversation Mode (Phase 62) re-exposes the exact
// same VoiceCommandResult useVoiceCommands() already produces
// (useVoiceConversation's own lastResult = voice.lastResult, unchanged
// by this phase), so it gets the identical ui_action rendering added to
// voice-transcript.tsx — same UiActionCard, same isValidUiAction gate,
// no new data plumbing.

function baseAiChatResult(ui_actions: UiAction[]): AiChatResult {
  return {
    answer: "Here is the Automation Center status.",
    status: "ok",
    tool_calls: [{ tool_name: "get_automation_status", status: "executed", duration_ms: 80 }],
    model: "claude-sonnet-5",
    input_tokens: 90,
    output_tokens: 15,
    duration_ms: 400,
    request_id: "req-conv-1",
    ui_actions,
    active_context: null,
    speech_text: null,
  };
}

function baseConversationReturn(overrides: Partial<ReturnType<typeof useVoiceConversationModule.useVoiceConversation>> = {}) {
  return {
    conversationState: "stopped" as const,
    isActive: false,
    isMuted: false,
    isSupported: true,
    speechSynthesisSupported: true,
    transcript: "",
    lastResult: null as VoiceCommandResult | null,
    errorMessage: null,
    startConversation: vi.fn(),
    endConversation: vi.fn(),
    toggleMute: vi.fn(),
    // Global JARVIS-style assistant — additive fields VoiceConversationPanel
    // itself never reads, but required by the real VoiceConversationApi type.
    recognitionState: "idle" as const,
    isSpeaking: false,
    stopSpeaking: vi.fn(),
    replay: vi.fn(),
    // Voice Phase 4 (master task Part 7) — additive fields
    // VoiceConversationPanel itself never reads either, same reasoning.
    liveDisplayText: null as string | null,
    ttsFallbackNotice: null as string | null,
    // Step 4 (Dashboard 3D/motion redesign) — additive field
    // VoiceConversationPanel itself never reads either, same reasoning.
    handleTranscript: vi.fn(),
    ...overrides,
  };
}

describe("VoiceConversationPanel — Phase 75 ui_action rendering", () => {
  it("renders a real clickable action for a valid ui_action in the conversation's lastResult", () => {
    vi.spyOn(useVoiceConversationModule, "useVoiceConversation").mockReturnValue(
      baseConversationReturn({
        isActive: true,
        lastResult: {
          transcript: "automation status",
          recognized: true,
          matchedIntentId: null,
          targetRoute: null,
          permission: null,
          executionKind: "answered",
          responseText: "Here is the Automation Center status.",
          aiChatResult: baseAiChatResult([{ type: "OPEN_AUTOMATION_CENTER", parameters: {}, risk_level: "READ_ONLY" }]),
        },
      })
    );

    render(<VoiceConversationPanel />);
    expect(screen.getByRole("link", { name: /open automation center/i })).toHaveAttribute("href", "/automation");
  });

  it("renders nothing when lastResult has no aiChatResult", () => {
    vi.spyOn(useVoiceConversationModule, "useVoiceConversation").mockReturnValue(
      baseConversationReturn({
        isActive: true,
        lastResult: {
          transcript: "open stock",
          recognized: true,
          matchedIntentId: "nav.stock",
          targetRoute: "/stock",
          permission: null,
          executionKind: "navigated",
          responseText: "Opening Stock.",
        },
      })
    );
    render(<VoiceConversationPanel />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("renders nothing when lastResult is null (conversation not started yet)", () => {
    vi.spyOn(useVoiceConversationModule, "useVoiceConversation").mockReturnValue(baseConversationReturn());
    render(<VoiceConversationPanel />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("renders nothing for a malformed ui_action", () => {
    vi.spyOn(useVoiceConversationModule, "useVoiceConversation").mockReturnValue(
      baseConversationReturn({
        isActive: true,
        lastResult: {
          transcript: "x",
          recognized: true,
          matchedIntentId: null,
          targetRoute: null,
          permission: null,
          executionKind: "answered",
          responseText: "x",
          aiChatResult: baseAiChatResult([{ type: "OPEN_SALES", parameters: { extra: "bad" } } as unknown as UiAction]),
        },
      })
    );
    render(<VoiceConversationPanel />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("shows an honest error message without crashing, and without ever fabricating a ui_action, when errorMessage is set", () => {
    vi.spyOn(useVoiceConversationModule, "useVoiceConversation").mockReturnValue(
      baseConversationReturn({ isActive: true, errorMessage: "Microphone permission was denied." })
    );
    render(<VoiceConversationPanel />);
    expect(screen.getByText("Microphone permission was denied.")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("existing spoken/displayed response text still renders unchanged alongside the new action", () => {
    vi.spyOn(useVoiceConversationModule, "useVoiceConversation").mockReturnValue(
      baseConversationReturn({
        isActive: true,
        lastResult: {
          transcript: "automation status",
          recognized: true,
          matchedIntentId: null,
          targetRoute: null,
          permission: null,
          executionKind: "answered",
          responseText: "Here is the Automation Center status.",
          aiChatResult: baseAiChatResult([{ type: "OPEN_AUTOMATION_CENTER", parameters: {}, risk_level: "READ_ONLY" }]),
        },
      })
    );
    render(<VoiceConversationPanel />);
    expect(screen.getByText("Here is the Automation Center status.")).toBeInTheDocument();
  });
});
