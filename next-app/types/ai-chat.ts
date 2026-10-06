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

// Phase 72 — mirrors agent_core/llm/actions.py's ACTION_PARAM_SCHEMA
// exactly (the backend's own allowlist; this is the frontend's
// independent, second allowlist — see action-registry.ts). A discriminated
// union, never a loose `{type: string; parameters: Record<string, unknown>}`
// — an action type not listed here simply does not type-check, and
// action-registry.ts's own exhaustiveness check catches any drift between
// the two at compile time.
export type UiAction =
  | { type: "OPEN_CUSTOMER"; parameters: { canonical_customer_id: string; display_name: string }; risk_level: "READ_ONLY" }
  | { type: "OPEN_QUOTATION"; parameters: { quote_no: string }; risk_level: "READ_ONLY" }
  | { type: "OPEN_INVOICE"; parameters: { invoice_no: string }; risk_level: "READ_ONLY" }
  | { type: "GENERATE_QUOTATION_PDF"; parameters: { quote_no: string; download_url: string }; risk_level: "READ_ONLY" }
  | { type: "GENERATE_CUSTOMER_HISTORY_PDF"; parameters: { canonical_customer_id: string; display_name: string; download_url: string }; risk_level: "READ_ONLY" }
  | { type: "GENERATE_SALES_REPORT_PDF"; parameters: { month: string; year: number; download_url: string }; risk_level: "READ_ONLY" };

export interface AiChatResult {
  answer: string;
  status: AiChatStatus;
  tool_calls: AiToolCall[];
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  duration_ms: number | null;
  request_id: string | null;
  ui_actions: UiAction[];
}
