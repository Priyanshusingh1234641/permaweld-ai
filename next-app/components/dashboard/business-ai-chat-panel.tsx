"use client";
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Sparkles, ThumbsUp, ThumbsDown, HelpCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { askBusinessAi, submitAiFeedback, type AiFeedbackCategory } from "@/lib/api/ai-chat";
import { isValidUiAction } from "@/lib/actions/action-registry";
import { UiActionCard } from "@/components/chat/ui-action-card";
import type { AiChatResult } from "@/types/ai-chat";

// Phase 42 — Claude reasoning + controlled tool-calling layer, integrated
// into the existing Command Center (no separate AI application). Shows the
// user's question, the final grounded answer, which real Permaweld tools
// were used, and the response status — never internal prompts, API keys,
// or raw tool payloads.
//
// Phase 48 Section 4 — adds the minimal feedback affordance the phase
// asks for (correct / needs clarification / incorrect + optional
// explanation) directly on each turn. Deliberately not a redesign: three
// small buttons and one optional textarea, no new page, no modal.
//
// Phase 63 — follow-up questions now carry conversational context: each
// submit() sends the last few answered turns (buildHistory() below)
// alongside the new question, so "and what about last month?" resolves
// against what was actually just discussed. This is ephemeral UI state
// only — the SAME `turns` array already kept here for display, never a
// new store, never persisted beyond this component's lifetime.
//
// Phase 72 — a turn's result may carry ui_actions (agent_core/llm/
// actions.py): a typed, server-validated hint such as "open this
// customer" or "this PDF is ready". Re-validated AGAIN here via
// isValidUiAction() (the frontend's own independent allowlist gate)
// before ever reaching UiActionCard, which is the only place a UiAction
// becomes a real <Link> or PDF-download click — never free-form AI text,
// never an eval, never a raw href built from unvalidated input.
interface Turn {
  question: string;
  result?: AiChatResult;
  error?: string;
  feedback?: { category: AiFeedbackCategory; explanation?: string };
}

const STATUS_LABEL: Record<AiChatResult["status"], string> = {
  ok: "Answered",
  limited: "Reached lookup limit",
  unavailable: "AI unavailable",
  invalid_request: "Invalid request",
};

const FEEDBACK_LABEL: Record<AiFeedbackCategory, string> = {
  CORRECT: "Marked correct",
  NEEDS_CLARIFICATION: "Marked as needing clarification",
  INCORRECT_FACT: "Marked incorrect",
  WRONG_CUSTOMER: "Wrong customer",
  MISSING_DATA: "Missing data",
  WRONG_TOOL: "Wrong tool",
  UNHELPFUL_REASONING: "Unhelpful",
  SYSTEM_ERROR: "System error",
  OTHER: "Other",
};

function FeedbackControls({ turn, onSubmit }: { turn: Turn; onSubmit: (category: AiFeedbackCategory, explanation?: string) => void }) {
  const [explaining, setExplaining] = useState<AiFeedbackCategory | null>(null);
  const [explanation, setExplanation] = useState("");

  if (turn.feedback) {
    return (
      <p className="text-xs text-muted-foreground">
        {FEEDBACK_LABEL[turn.feedback.category]}
        {turn.feedback.explanation ? ` — “${turn.feedback.explanation}”` : ""} · thank you
      </p>
    );
  }

  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-1.5">
        <span className="text-xs text-muted-foreground">Was this answer helpful?</span>
        <Button size="icon" variant="ghost" aria-label="Correct" onClick={() => onSubmit("CORRECT")}>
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
          <Button size="sm" variant="secondary" onClick={() => onSubmit(explaining, explanation.trim() || undefined)}>
            Send
          </Button>
        </div>
      )}
    </div>
  );
}

function TurnView({ turn, onFeedback }: { turn: Turn; onFeedback: (turn: Turn, category: AiFeedbackCategory, explanation?: string) => void }) {
  return (
    <li className="space-y-1.5 rounded-[var(--radius-control)] border border-border p-3">
      <p className="text-sm font-medium text-foreground">{turn.question}</p>
      {turn.error && <p className="text-sm text-danger">{turn.error}</p>}
      {turn.result && (
        <>
          <p className="text-sm text-muted-foreground">{turn.result.answer}</p>
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <Badge variant={turn.result.status === "ok" ? "success" : turn.result.status === "unavailable" ? "danger" : "warning"}>
              {STATUS_LABEL[turn.result.status]}
            </Badge>
            {turn.result.tool_calls.map((t, i) => (
              <Badge key={i} variant="neutral">
                {t.tool_name}
              </Badge>
            ))}
          </div>
          {turn.result.ui_actions.filter(isValidUiAction).length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1">
              {turn.result.ui_actions.filter(isValidUiAction).map((action, i) => (
                <UiActionCard key={i} action={action} />
              ))}
            </div>
          )}
          {turn.result.status === "ok" && (
            <FeedbackControls turn={turn} onSubmit={(category, explanation) => onFeedback(turn, category, explanation)} />
          )}
        </>
      )}
    </li>
  );
}

// Phase 63 — the last few ANSWERED turns, oldest first, as plain
// {role, content} pairs for the backend's conversational-context
// parameter. Only answered turns (a real question + a real tool-grounded
// answer) are included — an error turn carries no business content worth
// Claude treating as prior context. Capped client-side too (backend caps
// independently via MAX_HISTORY_MESSAGES) so the request body itself
// never grows unbounded in a very long session.
const MAX_HISTORY_TURNS = 5;

function buildHistory(turns: Turn[]): { role: "user" | "assistant"; content: string }[] {
  return turns
    .filter((t): t is Turn & { result: AiChatResult } => Boolean(t.result))
    .slice(-MAX_HISTORY_TURNS)
    .flatMap((t) => [
      { role: "user" as const, content: t.question },
      { role: "assistant" as const, content: t.result.answer },
    ]);
}

export function BusinessAiChatPanel() {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  // Phase 66 — one stable id for the life of this panel, so the NEW
  // opt-in persistent memory store (if the user has turned it on in
  // Settings) groups this session's turns together for a later "delete
  // this conversation" request. Purely a grouping key — has no effect on
  // `history` above or on how this same turn is actually answered.
  const [conversationId] = useState(() => `text_${crypto.randomUUID()}`);

  const mutation = useMutation({
    mutationFn: ({ message, history }: { message: string; history: ReturnType<typeof buildHistory> }) => askBusinessAi(message, "text", history, conversationId),
    onSuccess: (result, { message }) => {
      setTurns((prev) => [...prev, { question: message, result }]);
    },
    onError: (error: unknown, { message }) => {
      setTurns((prev) => [...prev, { question: message, error: error instanceof Error ? error.message : "Could not reach the AI assistant." }]);
    },
  });

  const submit = () => {
    const trimmed = question.trim();
    if (!trimmed || mutation.isPending) return;
    mutation.mutate({ message: trimmed, history: buildHistory(turns) });
    setQuestion("");
  };

  const handleFeedback = (turn: Turn, category: AiFeedbackCategory, explanation?: string) => {
    if (!turn.result) return;
    // Optimistic — the buttons swap for a thank-you immediately; a failed
    // submission (rare, and non-critical to normal AI chat use) is not
    // retried automatically so it never blocks the user's next question.
    setTurns((prev) => prev.map((t) => (t === turn ? { ...t, feedback: { category, explanation } } : t)));
    submitAiFeedback({
      question: turn.question,
      toolsUsed: turn.result.tool_calls.map((t) => t.tool_name),
      groundedAnswerStatus: turn.result.status,
      accepted: category === "CORRECT",
      issueCategory: category,
      explanation,
      requestId: turn.result.request_id,
      latencyMs: turn.result.duration_ms,
      toolCallCount: turn.result.tool_calls.length,
      inputTokens: turn.result.input_tokens,
      outputTokens: turn.result.output_tokens,
    }).catch(() => {
      // Silently ignored — feedback is a courtesy signal, not a required
      // step in the business-question workflow (Section 4: "Do not
      // interrupt normal business use").
    });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Sparkles className="size-4" /> Ask Business AI
        </CardTitle>
        <CardDescription>
          Answers come only from real Permaweld tools (Customer 360, Sales, Outstanding, Stock, Collection &amp; Cash
          Flow, Business Intelligence, Recommendations, Tally) — never invented. Remembers this conversation&apos;s
          recent turns, so you can ask follow-up questions naturally.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {turns.length > 0 && (
          <ul className="space-y-2">
            {turns.map((turn, i) => (
              <TurnView key={i} turn={turn} onFeedback={handleFeedback} />
            ))}
          </ul>
        )}
        <div className="flex gap-2">
          <Input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") submit();
            }}
            placeholder="e.g. Show me outstanding and recent sales for Steer Engineering"
            disabled={mutation.isPending}
          />
          <Button onClick={submit} disabled={mutation.isPending || !question.trim()}>
            {mutation.isPending ? "Asking..." : "Ask"}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
