"use client";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { ThumbsUp, ThumbsDown, HelpCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { askBusinessAi, submitAiFeedback, type AiFeedbackCategory } from "@/lib/api/ai-chat";
import { isValidUiAction } from "@/lib/actions/action-registry";
import { normalizeScreenContext } from "@/lib/screen-context";
import { UiActionCard } from "@/components/chat/ui-action-card";
import { AssistantAvatar, TypingDotsBubble } from "@/components/chat/assistant-avatar";
import { AnswerCharts } from "@/components/chat/answer-chart";
import { AnswerBody } from "@/components/chat/answer-body";
import { Reveal } from "@/components/motion/stagger";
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

// UI-match pass — chat-bubble treatment matching the reference's "Sage AI"
// panel (user question as a right-aligned dark bubble, assistant answer as
// a left-aligned bubble with a small avatar). Purely a layout/visual
// change — every piece of real content (question, answer, status badge,
// tool-call badges, ui_actions, feedback controls) this component already
// rendered is still rendered, unchanged, just restyled as bubbles instead
// of a bordered list item. Shared with /command-center (Phase 42's
// original host), so nothing here assumes Command Deck's ai-workspace
// scope is active — it reads theme-reactive tokens either way.
// Step 4 — AssistantAvatar itself moved to components/chat/assistant-
// avatar.tsx (shared with the restyled VoiceAssistant panel); byte-
// identical markup, just relocated.


// Owner requirement 6, 2026-12-06 — "never 'Could not reach the AI
// assistant' without a reason — show a clear category (AI timeout / data
// unavailable / rate limit), log it, offer Retry."
//
// Two distinct failure shapes reach this panel and BOTH used to render
// one flat red sentence with no category and no way to retry except
// retyping the question:
//   - a transport failure (the request never completed) — `turn.error`,
//     which was always the bare string "Could not reach the AI
//     assistant.";
//   - a completed response whose status is "unavailable" — which now
//     carries error_label/error_detail/retryable from the backend's own
//     single classification (agent_core/llm/service.py's ERROR_CATEGORIES).
// This component renders either, with the category named and a Retry
// button whenever retrying could plausibly help.
function ErrorBubble({ label, detail, onRetry }: { label: string; detail: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2">
      <AssistantAvatar />
      <div className="max-w-[85%] space-y-1.5 rounded-2xl rounded-tl-sm border border-danger/30 bg-danger-soft px-3 py-2">
        <p className="text-sm font-semibold text-danger">{label}</p>
        <p className="text-xs text-danger/90">{detail}</p>
        {onRetry && (
          <Button size="sm" variant="secondary" onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
    </div>
  );
}

function TurnView({
  turn,
  index,
  onFeedback,
  onRetry,
}: {
  turn: Turn;
  index: number;
  onFeedback: (turn: Turn, category: AiFeedbackCategory, explanation?: string) => void;
  onRetry: (turn: Turn) => void;
}) {
  return (
    // Step 4 — stagger entrance wraps the INNER content, not the <li>
    // itself: Reveal's own wrapper is a plain div, and a div can't sit
    // between a <ul> and its <li> without breaking list semantics (see
    // Reveal's own header comment on this exact pitfall).
    <li className="space-y-2">
      <Reveal index={index} className="space-y-2">
      <div className="flex justify-end">
        <p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-3 py-2 text-sm font-medium text-primary-foreground">{turn.question}</p>
      </div>
      {turn.error && (
        <ErrorBubble
          label="Could not reach the AI assistant"
          detail={`${turn.error} Permaweld's own dashboards and reports are unaffected.`}
          onRetry={() => onRetry(turn)}
        />
      )}
      {turn.result && turn.result.status === "unavailable" && (
        <ErrorBubble
          label={turn.result.error_label ?? "AI unavailable"}
          detail={turn.result.error_detail ?? turn.result.answer}
          // `retryable` is null on an older/unknown response shape — treat
          // that as retryable, since offering a retry that turns out not
          // to help is a far smaller failure than hiding one that would.
          onRetry={turn.result.retryable === false ? undefined : () => onRetry(turn)}
        />
      )}
      {turn.result && turn.result.status !== "unavailable" && (
        <div className="flex items-start gap-2">
          <AssistantAvatar />
          {/* A charted answer gets the full bubble width — 85% of a chat
              column is too narrow for an axis plus its tick labels. */}
          <div
            className={`space-y-1.5 rounded-2xl rounded-tl-sm border border-border bg-surface-muted/60 px-3 py-2 ${
              Array.isArray(turn.result.charts) && turn.result.charts.length > 0 ? "w-full" : "max-w-[85%]"
            }`}
          >
            <AnswerBody text={turn.result.answer} provenance={turn.result.provenance} />
            {/* PermaBot analyst mode, 2026-12-13 — the turn's charts, under
                the answer text and above the tool badges. Placed AFTER the
                text on purpose: the text is the answer and must be
                readable on its own (a chart can be scrolled out of view,
                or read aloud not at all), the chart only restates it. Each
                spec is re-validated inside AnswerCharts before it renders;
                an invalid one draws nothing. */}
            <AnswerCharts charts={turn.result.charts} />
            <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
              {/* "unavailable" is rendered by ErrorBubble above and can
                  never reach here, so this badge is only ever success
                  (ok) or warning (limited / invalid_request). */}
              <Badge variant={turn.result.status === "ok" ? "success" : "warning"}>{STATUS_LABEL[turn.result.status]}</Badge>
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
          </div>
        </div>
      )}
      </Reveal>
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

// Dashboard 3D/motion redesign — initialQuestion is additive and optional:
// every existing caller (Command Deck's own embedded panel) omits it and
// is byte-identical to before. Lets the new dashboard header search bar
// (app/(dashboard)/dashboard/page.tsx) navigate to Command Deck with a
// typed question and have it ask automatically, reusing this panel's own
// existing submit() path — not a second way of calling the AI.
export function BusinessAiChatPanel({ initialQuestion }: { initialQuestion?: string } = {}) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  // Phase 66 — one stable id for the life of this panel, so the NEW
  // opt-in persistent memory store (if the user has turned it on in
  // Settings) groups this session's turns together for a later "delete
  // this conversation" request. Purely a grouping key — has no effect on
  // `history` above or on how this same turn is actually answered.
  const [conversationId] = useState(() => `text_${crypto.randomUUID()}`);
  // Phase 90 — the current route, normalized against the known-page
  // whitelist (lib/screen-context.ts). Recomputed on every render so a
  // submit() always sends the screen the user is ACTUALLY looking at right
  // now, not whatever it was when the panel first mounted.
  const currentScreen = normalizeScreenContext(usePathname());

  const mutation = useMutation({
    mutationFn: ({ message, history }: { message: string; history: ReturnType<typeof buildHistory> }) =>
      askBusinessAi(message, "text", history, conversationId, currentScreen),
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

  // Owner requirement 6, 2026-12-06 — "offer Retry". Drops the failed
  // turn and re-asks that exact question through the SAME mutation
  // submit() uses (never a second AI-calling path), with the history
  // rebuilt from the turns that remain — so a retry is a clean re-ask,
  // not a follow-up to its own failure.
  const retryTurn = (failed: Turn) => {
    if (mutation.isPending) return;
    const remaining = turns.filter((t) => t !== failed);
    setTurns(remaining);
    mutation.mutate({ message: failed.question, history: buildHistory(remaining) });
  };

  // Fires at most once per mount (hasAutoSubmitted ref), through the
  // exact same mutation.mutate() call submit() itself uses — never a
  // second AI-calling path. mutation/submit/turns are deliberately
  // excluded from deps: this effect's only job is "run once on mount if
  // initialQuestion was provided," not "re-run submit whenever any of its
  // closed-over values change."
  const hasAutoSubmitted = useRef(false);
  useEffect(() => {
    const trimmed = initialQuestion?.trim();
    if (!trimmed || hasAutoSubmitted.current) return;
    hasAutoSubmitted.current = true;
    mutation.mutate({ message: trimmed, history: [] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuestion]);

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
      // MASTER TASK v3, Item 9 (2026-11-10) — the real answer text,
      // verbatim, so a reviewer can read what was actually rated.
      // dataAsOf is omitted: AiChatResult carries no single per-turn
      // as-of date (a multi-tool answer can combine sources with
      // different real dates) — never guessed or fabricated here.
      answer: turn.result.answer,
    }).catch(() => {
      // Silently ignored — feedback is a courtesy signal, not a required
      // step in the business-question workflow (Section 4: "Do not
      // interrupt normal business use").
    });
  };

  // Phase 83B Section 19 — a minimal, optional indicator of the
  // conversation's own structured entity context (agent_core/llm/
  // conversation_context.py), read straight off the most recent turn's
  // already-returned active_context — no new fetch, no new store. null
  // whenever nothing is active yet, exactly as it always has been for
  // every turn before this phase existed.
  const activeContext = turns.length > 0 ? turns[turns.length - 1].result?.active_context : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <AssistantAvatar />
          Ask Business AI
        </CardTitle>
        <CardDescription>
          Answers come only from real Permaweld tools (Customer 360, Sales, Outstanding, Stock, Collection &amp; Cash
          Flow, Business Intelligence, Recommendations, Tally) — never invented. Remembers this conversation&apos;s
          recent turns, so you can ask follow-up questions naturally.
        </CardDescription>
        {activeContext?.active_customer && (
          <p className="text-xs text-muted-foreground">
            Context: {activeContext.active_customer.customer_name}
            {activeContext.active_document && ` · ${activeContext.active_document.document_type} ${activeContext.active_document.document_reference}`}
          </p>
        )}
      </CardHeader>
      <CardContent className="space-y-3">
        {(turns.length > 0 || mutation.isPending) && (
          <ul className="space-y-2">
            {turns.map((turn, i) => (
              <TurnView key={i} turn={turn} index={i} onFeedback={handleFeedback} onRetry={retryTurn} />
            ))}
            {/* Step 4 — reference: .dots typing indicator. Only ever shown
                while a real request is actually in flight; replaced by the
                real answer the instant it resolves, same as every other
                honest loading state in this codebase. */}
            {mutation.isPending && (
              <li>
                <Reveal index={turns.length} className="block">
                  <TypingDotsBubble />
                </Reveal>
              </li>
            )}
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
