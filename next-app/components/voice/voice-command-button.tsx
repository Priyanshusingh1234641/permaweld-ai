"use client";
import { Mic, Volume2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import type { VoiceRecognitionState } from "@/types/voice";

// Smart Features Phase 6 — the floating trigger. Purely presentational:
// state comes entirely from useVoiceCommands(), nothing is decided here.
export function VoiceCommandButton({ state, onClick }: { state: VoiceRecognitionState; onClick: () => void }) {
  const listening = state === "listening";
  // Phase 27 — a third at-a-glance state so the button itself (visible even
  // while the dialog is closed) shows the assistant is talking, not just
  // listening.
  const speaking = state === "speaking";
  return (
    <button
      onClick={onClick}
      aria-label="Ask Permaweld — voice command"
      className={cn(
        "fixed bottom-6 right-6 z-50 flex h-14 w-14 items-center justify-center rounded-full shadow-card transition-colors",
        listening
          ? "animate-pulse bg-danger text-white"
          : speaking
            ? "animate-pulse bg-success text-white"
            : "bg-primary text-primary-foreground hover:opacity-90"
      )}
    >
      {speaking ? <Volume2 className="size-6" /> : <Mic className="size-6" />}
    </button>
  );
}
