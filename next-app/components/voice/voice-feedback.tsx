"use client";
import { useState } from "react";
import { ThumbsUp, ThumbsDown, HelpCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { submitAiFeedback, type AiFeedbackCategory } from "@/lib/api/ai-chat";
import type { VoiceCommandResult } from "@/types/voice";

// Phase 52 Section 27 — reuses the EXISTING Phase 48/51 feedback pipeline
// (the same submitAiFeedback() the text Ask Business AI panel's
// FeedbackControls already calls — see business-ai-chat-panel.tsx) so a
// voice-sourced Claude answer produces the identical feedback/evaluation
// metadata a text answer does. No new store, no new endpoint, no
// automatic training — this is a courtesy signal exactly like the text
// panel's own, never required to continue using voice.
export function VoiceFeedback({ result }: { result: VoiceCommandResult }) {
  const [explaining, setExplaining] = useState<AiFeedbackCategory | null>(null);
  const [explanation, setExplanation] = useState("");
  const [submitted, setSubmitted] = useState<AiFeedbackCategory | null>(null);

  if (result.executionKind !== "answered" || !result.aiChatResult) return null;
  const aiChatResult = result.aiChatResult;

  if (submitted) {
    return <p className="text-xs text-muted-foreground">Thanks for the feedback.</p>;
  }

  function submit(category: AiFeedbackCategory, explanationText?: string) {
    setSubmitted(category);
    submitAiFeedback({
      question: result.transcript,
      toolsUsed: aiChatResult.tool_calls.map((t) => t.tool_name),
      groundedAnswerStatus: aiChatResult.status,
      accepted: category === "CORRECT",
      issueCategory: category,
      explanation: explanationText,
      requestId: aiChatResult.request_id,
      latencyMs: aiChatResult.duration_ms,
      toolCallCount: aiChatResult.tool_calls.length,
      inputTokens: aiChatResult.input_tokens,
      outputTokens: aiChatResult.output_tokens,
    }).catch(() => {
      // Courtesy signal only — a failed submission never blocks the next
      // voice question (same convention as the text panel).
    });
  }

  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-1.5">
        <span className="text-xs text-muted-foreground">Was this spoken answer helpful?</span>
        <Button size="icon" variant="ghost" aria-label="Correct" onClick={() => submit("CORRECT")}>
          <ThumbsUp className="size-3.5" />
        </Button>
        <Button size="icon" variant="ghost" aria-label="Needs clarification" onClick={() => setExplaining("NEEDS_CLARIFICATION")}>
          <HelpCircle className="size-3.5" />
        </Button>
        <Button size="icon" variant="ghost" aria-label="Incorrect" onClick={() => setExplaining("INCORRECT_FACT")}>
          <ThumbsDown className="size-3.5" />
        </Button>
      </div>
      {explaining && (
        <div className="flex items-center gap-1.5">
          <Input
            value={explanation}
            onChange={(e) => setExplanation(e.target.value)}
            placeholder="Optional — what was wrong?"
            className="h-7 text-xs"
          />
          <Button size="sm" variant="secondary" onClick={() => submit(explaining, explanation.trim() || undefined)}>
            Send
          </Button>
        </div>
      )}
    </div>
  );
}
