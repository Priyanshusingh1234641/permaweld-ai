import { apiFetch, ApiError } from "./client";
import type { AiChatResult } from "@/types/ai-chat";

// Voice Phase 2 (streaming) — thin client for POST /api/ai/chat/stream
// (server/src/routes/aiChat.routes.ts's new passthrough to FastAPI's
// POST /ai/chat/stream, agent_core/llm/service.py's
// ask_business_question_stream()). VOICE ONLY — there is no text-channel
// use of this; the existing askBusinessAi() (./ai-chat.ts) stays the one
// client for the text panel. Reuses apiFetch() for auth/refresh/
// credentials exactly like every other client in this directory — only
// the response handling differs (a live SSE byte stream instead of one
// JSON body).

export type AiChatStreamEvent =
  | { type: "display_delta"; text: string }
  | { type: "speech_sentence"; text: string }
  | ({ type: "done" } & AiChatResult);

export interface AskBusinessAiStreamArgs {
  message: string;
  history?: { role: "user" | "assistant"; content: string }[];
  conversationId?: string;
  currentScreen?: string;
  voiceLanguage?: string;
  // Aborts the underlying fetch — the SAME signal a barge-in handler
  // should pass so an in-flight stream is torn down (not left running
  // server-side for a user who already interrupted/moved on) the instant
  // a new recognition result or a manual stop arrives. See
  // use-voice-commands.ts's own wiring of this.
  signal?: AbortSignal;
}

// Parses the standard SSE "data: <json>\n\n" framing. Deliberately
// tolerant of a frame split across two chunk reads (buffers until a full
// "\n\n"-terminated frame is available) and of a blank keep-alive frame
// (skipped, never yielded) — a live network stream has no guarantee a
// chunk boundary lines up with an event boundary.
async function* parseSseStream(body: ReadableStream<Uint8Array>): AsyncGenerator<AiChatStreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let separatorIndex: number;
      while ((separatorIndex = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, separatorIndex);
        buffer = buffer.slice(separatorIndex + 2);
        const line = frame.split("\n").find((l) => l.startsWith("data:"));
        if (!line) continue;
        const json = line.slice("data:".length).trim();
        if (!json) continue;
        yield JSON.parse(json) as AiChatStreamEvent;
      }
    }
  } finally {
    reader.releaseLock();
  }
}

// Yields each event as it arrives; the caller's own loop (or a `for
// await` consumer) decides what to do per event type. Always ends with
// exactly one "done" event under normal completion — if the connection
// drops or the request is aborted before a "done" event arrives, the
// generator simply ends early (no synthetic "done" is fabricated here;
// callers that need a definite end-of-turn marker should treat
// generator completion without having seen "done" as the same
// "unavailable" case a network failure on the non-streaming endpoint
// already represents).
export async function askBusinessAiStream(args: AskBusinessAiStreamArgs): Promise<AsyncGenerator<AiChatStreamEvent>> {
  const res = await apiFetch("/api/ai/chat/stream", {
    method: "POST",
    body: JSON.stringify({
      message: args.message,
      channel: "voice",
      history: args.history ?? [],
      conversation_id: args.conversationId,
      current_screen: args.currentScreen,
      voice_language: args.voiceLanguage,
    }),
    signal: args.signal,
  });
  if (!res.ok || !res.body) {
    let errorBody: unknown = null;
    try {
      errorBody = await res.json();
    } catch {
      // non-JSON error body — leave errorBody null, ApiError.message still carries the status
    }
    throw new ApiError(res.status, errorBody);
  }
  return parseSseStream(res.body);
}
