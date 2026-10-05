import { AlertTriangle, Mic, MicOff, RotateCw, Sparkles, Volume2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import type { ConversationState } from "@/types/voice";

// Phase 71 — the Command Deck's central AI core. Purely a presentational
// mapping from the EXISTING useVoiceConversation() state machine
// (hooks/use-voice-conversation.ts, Phase 62) onto a restrained visual —
// no new voice/recognition logic, no new state here at all. "offline" is
// the one state this component adds that useVoiceConversation doesn't
// have a name for: it's shown by the caller when conversation.isSupported
// is false, never inferred here.
export type AiOrbState = ConversationState | "offline";

const STATE_META: Record<AiOrbState, { label: string; icon: React.ComponentType<{ className?: string }>; ring: string; pulse: boolean }> = {
  stopped: { label: "Idle", icon: Sparkles, ring: "border-border-strong", pulse: false },
  listening: { label: "Listening", icon: Mic, ring: "border-danger", pulse: true },
  processing: { label: "Thinking", icon: RotateCw, ring: "border-accent", pulse: true },
  speaking: { label: "Speaking", icon: Volume2, ring: "border-success", pulse: true },
  muted: { label: "Muted", icon: MicOff, ring: "border-warning", pulse: false },
  reconnecting: { label: "Reconnecting", icon: RotateCw, ring: "border-warning", pulse: true },
  offline: { label: "Offline", icon: AlertTriangle, ring: "border-muted-foreground", pulse: false },
};

// GPU-friendly only: the pulse is a plain CSS opacity/scale animation
// (Tailwind's built-in animate-pulse / animate-spin, both transform/
// opacity), never a particle system or canvas effect (Section 24/29/48).
// motion-safe: prefers-reduced-motion users get the identical static
// orb with no animation at all (Section 28).
export function AiOrb({ state, size = "lg" }: { state: AiOrbState; size?: "sm" | "lg" }) {
  const meta = STATE_META[state];
  const Icon = meta.icon;
  const dimension = size === "sm" ? "size-12" : "size-28";
  const iconSize = size === "sm" ? "size-5" : "size-10";

  return (
    <div className="flex flex-col items-center gap-2" role="status" aria-label={`Permaweld AI: ${meta.label}`}>
      <div className={cn("relative flex items-center justify-center rounded-full", dimension)}>
        <div
          className={cn(
            "absolute inset-0 rounded-full border-2 bg-accent-soft/40",
            meta.ring,
            meta.pulse && "motion-safe:animate-pulse"
          )}
        />
        <div className="absolute inset-[15%] rounded-full bg-primary/90 shadow-popover" />
        <Icon
          className={cn(
            "relative z-10 text-primary-foreground",
            iconSize,
            state === "processing" || state === "reconnecting" ? "motion-safe:animate-spin" : ""
          )}
        />
      </div>
      {size === "lg" && <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{meta.label}</p>}
    </div>
  );
}
