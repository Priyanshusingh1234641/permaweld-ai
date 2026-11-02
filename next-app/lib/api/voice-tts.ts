import { apiPost } from "./client";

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
  reason: "no_key" | "rate_limited" | "daily_cap" | "error" | null;
  audio_base64: string | null;
  content_type: string | null;
}

export interface SynthesizeSpeechArgs {
  text: string;
  languageCode: "en-IN" | "hi-IN";
  speaker?: string | null;
  pace?: number | null;
}

export function synthesizeSpeech(args: SynthesizeSpeechArgs) {
  return apiPost<VoiceTtsResult>("/api/voice/tts", {
    text: args.text,
    language_code: args.languageCode,
    speaker: args.speaker ?? undefined,
    pace: args.pace ?? undefined,
  });
}
