import type { Role } from "@/types/auth";
import type { AiChatResult } from "@/types/ai-chat";

// Minimal typed surface for the Web Speech API's SpeechRecognition —
// intentionally not the full spec, only the members
// hooks/use-voice-recognition.ts actually uses. TypeScript's bundled DOM
// lib does not (yet) ship these types, and the API itself is
// non-standard/vendor-prefixed (see VOICE_COMMAND_ARCHITECTURE.md's
// browser-compatibility findings) — declared here rather than reached for
// with `any`.
// ChatGPT-voice-like responsiveness phase — `isFinal` added to the outer
// (per-SpeechRecognitionResult) entry, matching the real DOM API's own
// shape. Optional, not required: every test double written before this
// phase omits it, and use-voice-recognition.ts treats a missing value as
// "final" (its own pre-existing, single-shot behavior) — this is a
// strictly additive type change, no existing caller needs updating.
export interface SpeechRecognitionResultEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal?: boolean }>;
}

export interface SpeechRecognitionErrorEvent {
  error: string;
}

export interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onstart: (() => void) | null;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
}

declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRecognitionLike;
    webkitSpeechRecognition?: new () => SpeechRecognitionLike;
  }
}

// Smart Features Phase 6 — Voice Command System. Every shape here is
// deterministic and traceable: nothing is an LLM completion, nothing is a
// guessed value. See VOICE_COMMAND_IMPLEMENTATION.md for the full design.

// Two distinct notions of "permission denied" exist and must never be
// conflated in the UI: `mic-permission-denied` is the OS/browser
// microphone permission (a device-level concern); `permission-denied` is
// the authenticated user's ROLE not being allowed to access the matched
// page/query (a business-authorization concern, reusing lib/domain/roles.ts).
export type VoiceRecognitionState =
  | "idle"
  | "listening"
  | "processing"
  | "speaking"
  | "success"
  | "unknown"
  | "ambiguous"
  | "permission-denied"
  | "blocked"
  | "mic-permission-denied"
  | "unsupported"
  | "error"
  | "empty";

export type VoiceIntentKind = "navigation" | "query" | "blocked";

export interface VoiceIntent {
  id: string;
  kind: VoiceIntentKind;
  /** Human label shown in the UI/history and used in permission-denied copy. */
  label: string;
  /** Deterministic trigger phrases — matched as normalized substrings, never regex/LLM. */
  triggers: string[];
  /** Real next-app route this intent navigates to (navigation and hybrid query+nav intents). */
  route?: string;
  /** Roles allowed to use this intent — always one of lib/domain/roles.ts's existing
   * exported arrays, or a literal ["md"] where that's what the real page/endpoint uses.
   * `null` means no restriction beyond being authenticated (not used by any Phase 6 intent
   * today, kept for type completeness). */
  roles: Role[];
  /** Present only on kind: "blocked" — the exact reason shown, never a vague refusal. */
  blockedReason?: string;
}

export interface VoiceMatch {
  status: "matched" | "ambiguous" | "unknown";
  intent?: VoiceIntent;
  /** Populated only when status is "ambiguous" — the real candidate intents, for the
   * clarification message. Never used to silently pick one. */
  candidates?: VoiceIntent[];
}

export interface VoicePermissionResult {
  allowed: boolean;
  deniedMessage?: string;
}

// Phase 52 — "answered" is a real 8th outcome, added for natural-language
// questions the deterministic matcher does not recognize (Section 5/6):
// the SAME existing Claude reasoning layer (agent_core/llm/service.py's
// ask_business_question(), already used by the text Ask Business AI
// panel) answered it. Deliberately distinct from "spoke-and-navigated" —
// a Claude answer never navigates anywhere, it only speaks/displays.
export type VoiceExecutionKind = "navigated" | "spoke-and-navigated" | "answered" | "denied" | "blocked" | "unknown" | "ambiguous" | "error";

export interface VoiceCommandResult {
  transcript: string;
  recognized: boolean;
  matchedIntentId: string | null;
  targetRoute: string | null;
  permission: VoicePermissionResult | null;
  executionKind: VoiceExecutionKind;
  /** What was actually said aloud (if voice response is on) or shown as the result line — always
   * derived from real data already fetched, never fabricated. */
  responseText: string;
  /** Phase 52 — present only when executionKind is "answered": the real, full AiChatResult
   * from the SAME Claude endpoint the text panel uses, carried through so the existing
   * Phase 48/51 feedback flow (submitAiFeedback) can be offered on a voice-sourced answer
   * exactly like it already is on a text one. Never used to re-derive responseText — that is
   * always set directly from aiChatResult.answer at the point of creation. */
  aiChatResult?: AiChatResult;
}

export interface VoiceHistoryEntry {
  id: string;
  timestamp: string;
  transcript: string;
  resultSummary: string;
  executionKind: VoiceExecutionKind;
}

// Phase 62 — Continuous Voice Conversation Mode. A distinct state space
// from VoiceRecognitionState above: that type describes the single-shot
// assistant's per-utterance outcome (idle/listening/.../success/error);
// this one describes the conversation MODE itself, which persists across
// many utterances. "stopped" = conversation mode is off (the default);
// "muted" = mode is on but the mic is deliberately suppressed;
// "reconnecting" = recovering from repeated recognition errors, never a
// silent infinite retry loop — see use-voice-conversation.ts.
export type ConversationState = "stopped" | "listening" | "processing" | "speaking" | "muted" | "reconnecting";
