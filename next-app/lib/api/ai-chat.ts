import { apiGet, apiPost } from "./client";
import type { AiChatResult } from "@/types/ai-chat";

// Phase 42 — any authenticated role may call this; per-tool authorization
// is enforced server-side (agent_core/llm/tools.py). role/username always
// come from the verified JWT on the server, never sent by this client.
//
// Phase 52 — `channel` ("text", the default, or "voice") is passed
// straight through to the same server-side ask_business_question() the
// text Ask Business AI panel already calls (see agent_core/llm/service.py)
// — it only selects a brevity instruction and a telemetry bucket, never a
// different Claude client, different tools, or different RBAC path.
//
// Phase 63 — `history`: the caller's own already-displayed prior turns of
// THIS conversation (oldest first), so a follow-up question ("and last
// month?") can resolve the customer/date/period the previous turn
// established. No new client-side storage — callers build this from
// state they already keep (BusinessAiChatPanel's own `turns`,
// useVoiceStore's own history). Never persisted by this function itself.
// Phase 66 — `conversationId`: an opaque grouping key for the NEW
// persistent conversation-memory store ONLY (agent_core/memory/) — has no
// effect on `history` or this call's own Claude request, and nothing is
// saved at all unless the user has separately opted in via Settings. If
// omitted, the backend groups turns by (channel, username, calendar day)
// instead of a precise session boundary.
//
// Phase 90 — `currentScreen`: an optional, already-normalized screen label
// (see lib/screen-context.ts's normalizeScreenContext()) describing which
// real Permaweld page the user is currently viewing. Purely an
// informational hint appended to Claude's system prompt
// (agent_core/llm/system_prompt.py) — it never selects a different tool
// set, never affects RBAC, and is never used server-side to infer a
// verified customer/document identity. Omitted entirely when the current
// route isn't a recognized page (byte-identical to every pre-Phase-90
// caller in that case).
// Generative JARVIS Voice — `voiceLanguage` ("english" | "hindi" |
// "hinglish"), optional, only ever meaningful when channel is "voice"
// (agent_core/llm/system_prompt.py ignores it otherwise). Already resolved
// to one concrete value by the caller (hooks/use-voice-commands.ts) before
// this function is called — "auto" is never sent, it's resolved to a real
// language client-side first, same reasoning current_screen's own
// normalization already follows.
export function askBusinessAi(
  message: string,
  channel: "text" | "voice" = "text",
  history: { role: "user" | "assistant"; content: string }[] = [],
  conversationId?: string,
  currentScreen?: string,
  voiceLanguage?: string
) {
  return apiPost<AiChatResult>("/api/ai/chat", {
    message,
    channel,
    history,
    conversation_id: conversationId,
    current_screen: currentScreen,
    voice_language: voiceLanguage,
  });
}

// Phase 48 Sections 2-4 — minimal operational feedback on one AI chat
// answer. request_id/latency_ms/tool_call_count/tokens are carried
// straight through from the AiChatResult the browser already has —
// nothing new is computed client-side. Idempotent server-side by
// (request_id, username): resubmitting for the same turn updates rather
// than duplicates.
export type AiFeedbackCategory =
  | "CORRECT"
  | "NEEDS_CLARIFICATION"
  | "INCORRECT_FACT"
  | "WRONG_CUSTOMER"
  | "MISSING_DATA"
  | "WRONG_TOOL"
  | "UNHELPFUL_REASONING"
  | "SYSTEM_ERROR"
  | "OTHER";

export interface SubmitAiFeedbackInput {
  question: string;
  toolsUsed: string[];
  groundedAnswerStatus: string;
  accepted: boolean;
  issueCategory?: AiFeedbackCategory;
  explanation?: string;
  requestId?: string | null;
  latencyMs?: number | null;
  toolCallCount?: number;
  inputTokens?: number | null;
  outputTokens?: number | null;
  // MASTER TASK v3, Item 9 (2026-11-10) — the 👍/👎 widget's own fields.
  // answer is the real AiChatResult.answer text; dataAsOf stays
  // undefined whenever the UI has no single unambiguous as-of date for
  // this turn (never guessed).
  answer?: string;
  dataAsOf?: string | null;
}

export function submitAiFeedback(input: SubmitAiFeedbackInput) {
  return apiPost<{ status: string; feedback_id: string }>("/api/ai/feedback", {
    question: input.question,
    tools_used: input.toolsUsed,
    grounded_answer_status: input.groundedAnswerStatus,
    accepted: input.accepted,
    issue_category: input.issueCategory,
    explanation: input.explanation,
    request_id: input.requestId ?? undefined,
    latency_ms: input.latencyMs ?? undefined,
    tool_call_count: input.toolCallCount,
    input_tokens: input.inputTokens ?? undefined,
    output_tokens: input.outputTokens ?? undefined,
    answer: input.answer,
    data_as_of: input.dataAsOf ?? undefined,
  });
}

// MASTER TASK v3, Item 9 (2026-11-10) — md-only review list.
export interface AiFeedbackListItem {
  feedback_id: string;
  created_at: string;
  username: string;
  role: string;
  question: string;
  answer: string;
  tools_used: string[];
  accepted: boolean;
  issue_category?: AiFeedbackCategory | null;
  explanation?: string | null;
  data_as_of?: string | null;
}

export function getAiFeedbackList(limit = 50) {
  return apiGet<{ feedback: AiFeedbackListItem[] }>(`/api/ai/feedback/list?limit=${encodeURIComponent(limit)}`);
}
