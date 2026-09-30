// Phase 42 — Claude API reasoning + controlled tool-calling layer. Mirrors
// agent_core/llm/client.py::ChatResult.to_dict() and
// agent_core/llm/service.py's "unavailable" shape exactly. The browser
// never sees an API key, a raw Anthropic response, or tool internals —
// only this already-summarized shape.

export interface AiToolCall {
  tool_name: string;
  status: "executed" | "unauthorized" | "unknown_tool" | "error";
  duration_ms: number;
}

export type AiChatStatus = "ok" | "limited" | "unavailable" | "invalid_request";

export interface AiChatResult {
  answer: string;
  status: AiChatStatus;
  tool_calls: AiToolCall[];
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  duration_ms: number | null;
  request_id: string | null;
}
