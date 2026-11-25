import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { VoiceTranscript } from "@/components/voice/voice-transcript";
import type { VoiceCommandResult } from "@/types/voice";
import type { AiChatResult, UiAction } from "@/types/ai-chat";

// Phase 75 — the floating voice assistant now renders the SAME
// ui_actions business-ai-chat-panel.tsx already does, from the SAME
// AiChatResult (use-voice-commands.ts already stored the full result as
// lastResult.aiChatResult before this phase — only the rendering was
// ever missing). Re-validated independently via isValidUiAction() here
// too — the SAME two-step gate the text panel uses, never a shortcut.

function makeAiChatResult(ui_actions: UiAction[]): AiChatResult {
  return {
    answer: "Here is the Outstanding summary.",
    status: "ok",
    tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 100 }],
    model: "claude-sonnet-5",
    input_tokens: 100,
    output_tokens: 20,
    duration_ms: 500,
    request_id: "req-voice-1",
    ui_actions,
    active_context: null,
    speech_text: null,
  };
}

function makeLastResult(aiChatResult?: AiChatResult): VoiceCommandResult {
  return {
    transcript: "show outstanding",
    recognized: true,
    matchedIntentId: null,
    targetRoute: null,
    permission: null,
    executionKind: "answered",
    responseText: aiChatResult?.answer ?? "Here is the Outstanding summary.",
    aiChatResult,
  };
}

describe("VoiceTranscript — Phase 75 ui_action rendering", () => {
  it("renders a real clickable navigation action for a valid OPEN_OUTSTANDING ui_action", () => {
    const result = makeLastResult(makeAiChatResult([{ type: "OPEN_OUTSTANDING", parameters: {}, risk_level: "READ_ONLY" }]));
    render(<VoiceTranscript state="success" transcript="show outstanding" lastResult={result} />);

    const link = screen.getByRole("link", { name: /open outstanding/i });
    expect(link).toBeInTheDocument();
    expect(link).toHaveAttribute("href", "/outstanding");
  });

  it("renders a real clickable action for OPEN_AUTOMATION_CENTER", () => {
    const result = makeLastResult(makeAiChatResult([{ type: "OPEN_AUTOMATION_CENTER", parameters: {}, risk_level: "READ_ONLY" }]));
    render(<VoiceTranscript state="success" transcript="show automation" lastResult={result} />);

    const link = screen.getByRole("link", { name: /open automation center/i });
    expect(link).toHaveAttribute("href", "/automation");
  });

  it("renders nothing when ui_actions is absent (no aiChatResult at all — a deterministic voice intent, not an AI answer)", () => {
    const result = makeLastResult(undefined);
    render(<VoiceTranscript state="success" transcript="show outstanding" lastResult={result} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("renders nothing when ui_actions is an empty array", () => {
    const result = makeLastResult(makeAiChatResult([]));
    render(<VoiceTranscript state="success" transcript="show outstanding" lastResult={result} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("renders nothing for a malformed ui_action (missing required parameter) — the frontend's own independent gate catches it even in voice", () => {
    const malformed = { type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cust_1" } } as unknown as UiAction;
    const result = makeLastResult(makeAiChatResult([malformed]));
    render(<VoiceTranscript state="success" transcript="show abc" lastResult={result} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("renders nothing when lastResult itself is null (e.g. before any command has run)", () => {
    render(<VoiceTranscript state="idle" transcript="" lastResult={null} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("still shows the spoken response text alongside the action — existing behavior is preserved, not replaced", () => {
    const result = makeLastResult(makeAiChatResult([{ type: "OPEN_SALES", parameters: {}, risk_level: "READ_ONLY" }]));
    render(<VoiceTranscript state="success" transcript="show sales" lastResult={result} />);
    expect(screen.getByText("Here is the Outstanding summary.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /open sales intelligence/i })).toBeInTheDocument();
  });

  it("renders multiple ui_actions if the AI response carries more than one", () => {
    const result = makeLastResult(
      makeAiChatResult([
        { type: "OPEN_OUTSTANDING", parameters: {}, risk_level: "READ_ONLY" },
        { type: "OPEN_SALES", parameters: {}, risk_level: "READ_ONLY" },
      ])
    );
    render(<VoiceTranscript state="success" transcript="show both" lastResult={result} />);
    expect(screen.getByRole("link", { name: /open outstanding/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /open sales intelligence/i })).toBeInTheDocument();
  });

  it("a deterministic (non-AI) voice command result with no aiChatResult never renders an action — only AI-sourced answers carry ui_actions", () => {
    const result: VoiceCommandResult = {
      transcript: "open stock page",
      recognized: true,
      matchedIntentId: "nav.stock",
      targetRoute: "/stock",
      permission: null,
      executionKind: "navigated",
      responseText: "Opening Stock.",
      // no aiChatResult — this is the existing deterministic-intent path, untouched by Phase 75
    };
    render(<VoiceTranscript state="success" transcript="open stock page" lastResult={result} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
