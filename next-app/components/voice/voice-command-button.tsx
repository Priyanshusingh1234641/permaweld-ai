"use client";
import { cn } from "@/lib/utils/cn";
import type { VoiceRecognitionState } from "@/types/voice";
import { AiOrb, type AiOrbState } from "./ai-orb";

// Smart Features Phase 6 — the floating trigger. Purely presentational:
// state comes entirely from useVoiceCommands(), nothing is decided here.
//
// Phase 89 — `wakeWordListening` (optional, honest default false) adds a
// third, visually DISTINCT indicator — a thin pulsing ring, never the same
// solid-fill treatment "listening"/"speaking" already use — so a user can
// tell "passively waiting for the wake word" apart from "actively
// recording your command" at a glance, exactly the explicit, visible
// microphone status this phase requires. Only ever rendered when the
// user has themselves turned wake-word listening on (see
// voice-assistant.tsx) — this component still decides nothing on its own.
//
// Live-review fix — the button's own glyph used to be a plain Mic/Volume2
// icon on a flat colored circle, never the reference's actual orb. Now
// renders the real AiOrb (purple gradient sphere, blinking eyes, idle
// float) so every place the assistant shows itself — header, message
// avatars, this floating trigger, Command Deck — is visually the same
// orb. AiOrb itself stays non-interactive here (no onActivate): this
// component's own <button> wrapper keeps the pre-existing "Ask
// Permaweld…" accessible name and onClick contract unchanged.
function mapRecognitionStateToOrbState(state: VoiceRecognitionState): AiOrbState {
  if (state === "listening") return "listening";
  if (state === "processing") return "processing";
  if (state === "speaking") return "speaking";
  return "stopped";
}

export function VoiceCommandButton({
  state,
  onClick,
  wakeWordListening = false,
}: {
  state: VoiceRecognitionState;
  onClick: () => void;
  wakeWordListening?: boolean;
}) {
  const orbState = mapRecognitionStateToOrbState(state);
  return (
    <button
      onClick={onClick}
      aria-label={wakeWordListening ? "Ask Permaweld — voice command (listening for wake word)" : "Ask Permaweld — voice command"}
      className={cn(
        "fixed bottom-6 right-6 z-50 rounded-full shadow-card",
        wakeWordListening && orbState === "stopped" ? "ring-2 ring-offset-2 ring-success animate-pulse" : ""
      )}
    >
      <AiOrb state={orbState} size="sm" />
    </button>
  );
}
