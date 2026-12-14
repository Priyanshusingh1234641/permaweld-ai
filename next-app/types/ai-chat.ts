// Phase 42 — Claude API reasoning + controlled tool-calling layer. Mirrors
// agent_core/llm/client.py::ChatResult.to_dict() and
// agent_core/llm/service.py's "unavailable" shape exactly. The browser
// never sees an API key, a raw Anthropic response, or tool internals —
// only this already-summarized shape.

export interface AiToolCall {
  tool_name: string;
  // Phase 91 — "cached" is a free repeat of an identical call already
  // answered earlier in the same turn (agent_core/llm/client.py's
  // run_chat() own per-call dedup); no UI currently branches on this
  // value, it is carried through only for honesty/telemetry.
  status: "executed" | "unauthorized" | "unknown_tool" | "error" | "cached";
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
  | { type: "GENERATE_SALES_REPORT_PDF"; parameters: { month: string; year: number; download_url: string }; risk_level: "READ_ONLY" }
  // Phase 83A — offer the EXISTING stock-report PDF endpoint; no
  // customer/month-year scoping exists for this report, so download_url
  // is the only real parameter.
  | { type: "GENERATE_STOCK_REPORT_PDF"; parameters: { download_url: string }; risk_level: "READ_ONLY" }
  // Phase 75 — flat navigation to an existing page, no pre-filter
  // parameters (none of these 4 target pages reads a search param).
  | { type: "OPEN_OUTSTANDING"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_SALES"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_STOCK"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_AUTOMATION_CENTER"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  // Phase 77 — navigate to /purchase-history pre-filtered to one real
  // party, same parameter shape as OPEN_CUSTOMER.
  | { type: "OPEN_PURCHASE_HISTORY"; parameters: { canonical_customer_id: string; display_name: string }; risk_level: "READ_ONLY" }
  // Phase 83A — backfilling ui_actions onto 5 previously answer-only
  // tools (Phase 83 audit Part D). Same flat-navigation shape as the
  // Phase 75 four above.
  | { type: "OPEN_RECOMMENDATIONS"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_COMMAND_CENTER"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_TALLY"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_FORECASTING"; parameters: Record<string, never>; risk_level: "READ_ONLY" }
  | { type: "OPEN_AI_MEMORY"; parameters: Record<string, never>; risk_level: "READ_ONLY" };

// Phase 83B — mirrors agent_core/llm/conversation_context.py's
// ConversationContext.snapshot() exactly: IDs/references only, never a
// full business record. null when nothing is active yet, or the caller
// sent no conversation_id at all (byte-identical to every pre-Phase-83B
// response in that case).
export interface ActiveContextSnapshot {
  active_customer: { customer_name: string; canonical_customer_id: string; confidence: string; source: string } | null;
  active_document: { document_type: string; document_reference: string; customer_name: string | null; canonical_customer_id: string | null; confidence: string; source: string } | null;
  active_view: string | null;
}

// PermaBot upgrade Phase 1, 2026-12-14 — see agent_core/llm/provenance.py.
// `data_as_of` is the EARLIEST as-of date across the sources behind this
// answer, because an answer is only as current as its oldest input; when
// the sources disagree, `as_of_conflict` is true and each source keeps
// its own date in `sources` so the breakdown can be shown. Either date
// field may be null — meaning "no source reported one", never today.
export interface AnswerProvenanceSource {
  source: string;
  label: string;
  tools: string[];
  data_as_of: string | null;
}

// The cost-basis footer — present only when a figure in the answer used a
// cost. `label` is the sentence as the backend composed it (one author:
// agent_core/contribution/config.py's tally_cost_as_of_note), shown
// verbatim rather than rebuilt here, so the screen, the answer and this
// line cannot say three different things.
export interface AnswerCostBasis {
  label: string;
  as_of: string | null;
}

export interface AnswerProvenance {
  sources: AnswerProvenanceSource[];
  data_as_of: string | null;
  as_of_conflict: boolean;
  cost_basis?: AnswerCostBasis | null;
  tool_count: number;
}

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
  // PermaBot analyst mode, 2026-12-13 — validated chart specs for this
  // turn (agent_core/llm/charts.py), empty for every turn that drew no
  // chart. Deliberately typed `unknown[]`, not ChartSpec[]: these arrive
  // as JSON over the network and are re-validated on this side by
  // lib/charts/chart-spec.ts's parseChartSpec() before anything renders,
  // so typing them as already-valid here would assert exactly the thing
  // that gate exists to check.
  //
  // Optional, for the same reason error_category and friends below are:
  // the backend does send it on every response shape
  // (agent_core/llm/service.py sets it, or defaults it to [], on every
  // exit path), but a fixture written before this field existed
  // legitimately has no such key. Consumers must treat a missing value
  // as [] — both renderers do, since AnswerCharts takes `unknown` and
  // Array.isArray-guards it.
  charts?: unknown[];
  // PermaBot upgrade Phase 1, 2026-12-14 — "every answer shows source +
  // data up to <date>". Built in code from the real tool payloads
  // (agent_core/llm/provenance.py) and validated there; null for a turn
  // that called no tool at all, since such an answer has no data behind
  // it and so carries no source claim.
  //
  // Typed concretely (unlike `charts` above) because this block is
  // composed entirely server-side from a closed vocabulary and is never
  // model-authored — there is no equivalent browser-side re-validation
  // gate for it to pre-empt.
  provenance?: AnswerProvenance | null;
  active_context: ActiveContextSnapshot | null;
  // Generative JARVIS Voice — present (possibly null) on every response
  // shape, mirroring agent_core/llm/service.py's own "always include the
  // key" convention for ui_actions/active_context above. Only ever
  // non-null for a channel:"voice" request whose answer Claude actually
  // structured into the DISPLAY/SPEECH format (agent_core/llm/
  // system_prompt.py's VOICE_CHANNEL_NOTE) — `answer` is ALWAYS the clean
  // display_text half regardless of channel; this is the Devanagari/
  // Indian-numeral SPEECH half to read aloud instead, when present. null
  // means "speak `answer` instead" — the same fallback for a text-channel
  // response, an error/unavailable/limited response, or a voice response
  // where Claude didn't follow the structured format.
  speech_text: string | null;
  // Owner requirement 6, 2026-12-06 — mirrors agent_core/llm/service.py's
  // ERROR_CATEGORIES: the backend's own single classification of WHY a
  // request failed, so the UI never has to re-derive a category from the
  // message text. Meaningfully populated only when `status` is
  // "unavailable" or "invalid_request"; null on a normal answer.
  //
  // Optional (not `| null` alone) on purpose, unlike ui_actions/
  // active_context/speech_text above: those predate every caller in this
  // repo, whereas these four are new, so a response built before this
  // change — including every existing test fixture — legitimately has no
  // such key. Consumers must treat a missing value the same as null, and
  // the chat panel does (see its `??` fallbacks and its deliberate
  // `retryable === false` check rather than a truthiness test).
  error_category?: AiChatErrorCategory | null;
  // A short human label for the category ("AI timeout", "Rate limit").
  error_label?: string | null;
  // One sentence explaining what it means for the user, and whether their
  // business data is affected (it never is — only the AI call failed).
  error_detail?: string | null;
  // Whether re-asking the same question could plausibly succeed. false
  // for a configuration problem or a safety block, where a Retry button
  // would only waste the user's time.
  retryable?: boolean | null;
}

// Mirrors agent_core/llm/service.py's ERROR_CATEGORIES keys exactly.
export type AiChatErrorCategory =
  | "ai_timeout"
  | "rate_limit"
  | "ai_unavailable"
  | "not_configured"
  | "data_unavailable"
  | "blocked"
  | "invalid_request"
  | "internal_error";
