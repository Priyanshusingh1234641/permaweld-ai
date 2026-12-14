import { apiFetch, apiGet, apiPost, ApiError } from "./client";

// Voice Phase 3 (master task Part 6) — thin client for POST /api/voice/tts
// (server/src/routes/voiceTts.routes.ts's passthrough to FastAPI's
// POST /voice/tts, fastapi_service/routers/voice_tts.py). Mirrors
// lib/api/ai-chat.ts's own pattern — role/username are resolved
// server-side from the verified JWT the Express layer forwards, never
// sent by this client.
//
// `unavailable: true` is a NORMAL, expected response shape (missing key,
// rate limited, daily cap hit, a Sarvam-side error) — never thrown as an
// exception; the caller (hooks/use-speech-synthesis.ts) reads `reason`
// and falls back to browser TTS. This function only throws for a genuine
// transport/auth failure (the same cases every other apiPost() caller in
// this codebase already handles the same way).
export interface VoiceTtsResult {
  unavailable: boolean;
  // "out_of_credits" added 2026-12-14: Sarvam returns 402
  // `insufficient_quota_error` (and the 429 `seat_budget_exhausted_error`)
  // when the credit balance is empty. It used to arrive as a generic
  // "error", or worse as "rate_limited", which reads as temporary when
  // it is not — voice stays off until someone tops up.
  reason: "no_key" | "rate_limited" | "daily_cap" | "out_of_credits" | "error" | null;
  audio_base64: string | null;
  content_type: string | null;
}

export interface SynthesizeSpeechArgs {
  text: string;
  languageCode: "en-IN" | "hi-IN";
  speaker?: string | null;
  pace?: number | null;
}

// MASTER TASK v2, item 11 — "make Sarvam the default engine when
// SARVAM_API_KEY is set." Reveals only a boolean, never the key itself.
export function getSarvamStatus() {
  return apiGet<{ available: boolean }>("/api/voice/tts/status");
}

export function synthesizeSpeech(args: SynthesizeSpeechArgs) {
  return apiPost<VoiceTtsResult>("/api/voice/tts", {
    text: args.text,
    language_code: args.languageCode,
    speaker: args.speaker ?? undefined,
    pace: args.pace ?? undefined,
  });
}

// MASTER TASK v2, item 9 — the TRUE Sarvam streaming endpoint. Returns a
// tagged union instead of throwing for the "unavailable" case (same
// never-an-exception-for-an-expected-degrade philosophy synthesizeSpeech()
// above follows) — the backend degrades every pre-flight failure to a
// 200 JSON body with the SAME {"unavailable": true, "reason": ...} shape
// POST /tts already returns (fastapi_service/routers/voice_tts.py's
// synthesize_stream()); this client tells the two apart by Content-Type,
// never by trying to parse audio bytes as JSON or vice versa.
export type SynthesizeSpeechStreamResult =
  | { unavailable: true; reason: VoiceTtsResult["reason"] }
  | { unavailable: false; stream: ReadableStream<Uint8Array>; contentType: string };

export async function synthesizeSpeechStream(args: SynthesizeSpeechArgs): Promise<SynthesizeSpeechStreamResult> {
  const res = await apiFetch("/api/voice/tts/stream", {
    method: "POST",
    body: JSON.stringify({
      text: args.text,
      language_code: args.languageCode,
      speaker: args.speaker ?? undefined,
      pace: args.pace ?? undefined,
    }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, body);
  }
  const contentType = res.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    const body = (await res.json()) as VoiceTtsResult;
    return { unavailable: true, reason: body.reason };
  }
  if (!res.body) {
    // No browser in practice lacks a streamable response body for a real
    // 200 audio/mpeg response — this is a defensive, honest fallback
    // rather than a silent crash if one ever does.
    return { unavailable: true, reason: "error" };
  }
  return { unavailable: false, stream: res.body, contentType };
}


// -------------------------------------------------------------------
// Credit state for the dashboard banner (owner request, 2026-12-14).
// -------------------------------------------------------------------
export type SarvamCreditStatus = "ok" | "low" | "exhausted" | "unknown";

export interface SarvamCreditEstimate {
  /** False when the owner has not recorded a dashboard balance yet.
   *  Sarvam has no balance API, so without that there is nothing to
   *  project from and the banner says so rather than guessing. */
  tracked: boolean;
  is_estimate?: boolean;
  recorded_balance_inr?: number;
  recorded_as_of?: string;
  spent_since_inr?: number;
  estimated_remaining_inr?: number;
  low_threshold_inr?: number;
  is_low?: boolean;
  note?: string;
}

export interface SarvamCreditState {
  status: SarvamCreditStatus;
  headline: string;
  note: string;
  last_failure_at?: string | null;
  last_failure_reason?: string | null;
  failure_count?: number;
  first_seen_exhausted_at?: string | null;
  last_alert_sent_at?: string | null;
  estimate: SarvamCreditEstimate;
  checked_at?: string;
}

/** Never throws for a credit-state read: a banner that cannot load must
 *  not take the dashboard down with it. */
export async function getSarvamCreditState(): Promise<SarvamCreditState> {
  try {
    return await apiGet<SarvamCreditState>("/api/voice/tts/credits");
  } catch {
    return {
      status: "unknown",
      headline: "Sarvam credit state could not be read",
      note: "The credit monitor could not be reached. Voice itself may still be working.",
      estimate: { tracked: false },
    };
  }
}
