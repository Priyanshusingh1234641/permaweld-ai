"use client";
import { Mic, Volume2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import type { VoiceRecognitionState } from "@/types/voice";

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
export function VoiceCommandButton({
  state,
  onClick,
  wakeWordListening = false,
}: {
  state: VoiceRecognitionState;
  onClick: () => void;
  wakeWordListening?: boolean;
}) {
  const listening = state === "listening";
  // Phase 27 — a third at-a-glance state so the button itself (visible even
  // while the dialog is closed) shows the assistant is talking, not just
  // listening.
  const speaking = state === "speaking";
  return (
    <button
      onClick={onClick}
      aria-label={wakeWordListening ? "Ask Permaweld — voice command (listening for wake word)" : "Ask Permaweld — voice command"}
      className={cn(
        "fixed bottom-6 right-6 z-50 flex h-14 w-14 items-center justify-center rounded-full shadow-card transition-colors",
        listening
          ? "animate-pulse bg-danger text-white"
          : speaking
            ? "animate-pulse bg-success text-white"
            : "bg-[radial-gradient(circle_at_35%_30%,#ffffff_0%,var(--ai-accent)_55%,var(--ai-accent)_100%)] text-white hover:opacity-90",
        wakeWordListening && !listening && !speaking ? "ring-2 ring-offset-2 ring-success animate-pulse" : ""
      )}
    >
      {speaking ? <Volume2 className="size-6" /> : <Mic className="size-6" />}
    </button>
  );
}
