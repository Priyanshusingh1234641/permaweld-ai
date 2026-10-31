import { AlertTriangle, Mic, MicOff, RotateCw, Sparkles, Volume2 } from "lucide-react";
import * as React from "react";
import { cn } from "@/lib/utils/cn";
import type { ConversationState } from "@/types/voice";

// Phase 71 (original), JARVIS Workspace upgrade (cinematic redesign),
// mic-activation fix, Global JARVIS-style Voice Assistant (this phase) —
// the cinematic AI core, now a shared global primitive rather than a
// Command-Deck-only one (moved here from components/command-deck/ai-orb.tsx
// — same component, same behavior, just relocated to reflect that the
// global hologram overlay now reuses it too; see voice-assistant.tsx).
// Still purely a presentational mapping from the EXISTING
// useVoiceConversation() state machine (hooks/use-voice-conversation.ts)
// onto a visual — no new voice/recognition logic, no new state beyond the
// two honest additions below.
//
// "offline" was the one state this component already added that
// useVoiceConversation doesn't have a name for (shown when
// conversation.isSupported is false). This phase adds two more, for the
// same reason — real states the hook's own ConversationState type cannot
// express on its own:
// - "waking": the brief, honest transitional state between a wake-word
//   match and the conversation pipeline actually going active (see
//   use-wake-word.ts's handoff fix) — never a guess, the caller only sets
//   this while it is actually waiting for that handoff.
// - "error": conversationState is "stopped" (not actively doing anything)
//   AND conversation.errorMessage is non-null (startConversation() clears
//   it, so this never lingers after a successful retry) — distinct from
//   "offline" (a structural browser limitation) because this is a
//   recoverable runtime failure (denied permission, lost connection),
//   with its own calmer, non-pulsing danger-colored treatment.
export type AiOrbState = ConversationState | "offline" | "waking" | "error";

// Derives the orb's visual state from the real useVoiceConversation() API
// plus the two caller-supplied signals it cannot see on its own (`waking`,
// and the derived "error" condition) — pure mapping, single source of
// truth shared by every caller (Command Deck's embedded orb and the
// global hologram overlay) instead of each re-deriving it slightly
// differently.
export function deriveOrbState({
  isSupported,
  conversationState,
  errorMessage = null,
  waking = false,
}: {
  isSupported: boolean;
  conversationState: ConversationState;
  errorMessage?: string | null;
  waking?: boolean;
}): AiOrbState {
  if (!isSupported) return "offline";
  // `waking` wins outright, regardless of conversationState — by the
  // time a caller sets it, startConversation() has usually already run
  // synchronously, which flips conversationState straight to "listening"
  // (see use-voice-conversation.ts) well before the real mic has
  // actually started — gating this on conversationState === "stopped"
  // would make "waking" essentially unreachable.
  if (waking) return "waking";
  if (conversationState === "stopped" && errorMessage) return "error";
  return conversationState;
}

const STATE_META: Record<
  AiOrbState,
  { label: string; icon: React.ComponentType<{ className?: string }>; ring: string; glow: string; pulse: boolean; spin: boolean }
> = {
  stopped: { label: "Idle", icon: Sparkles, ring: "border-accent/50", glow: "shadow-[0_0_30px_-5px_var(--accent)]", pulse: false, spin: false },
  waking: { label: "Waking Up", icon: Sparkles, ring: "border-accent", glow: "shadow-[0_0_50px_0px_var(--accent)]", pulse: true, spin: false },
  listening: { label: "Listening", icon: Mic, ring: "border-danger", glow: "shadow-[0_0_45px_0px_var(--danger)]", pulse: true, spin: false },
  processing: { label: "Thinking", icon: RotateCw, ring: "border-accent", glow: "shadow-[0_0_45px_0px_var(--accent)]", pulse: true, spin: true },
  speaking: { label: "Speaking", icon: Volume2, ring: "border-success", glow: "shadow-[0_0_45px_0px_var(--success)]", pulse: true, spin: false },
  muted: { label: "Muted", icon: MicOff, ring: "border-warning", glow: "shadow-[0_0_20px_-5px_var(--warning)]", pulse: false, spin: false },
  reconnecting: { label: "Reconnecting", icon: RotateCw, ring: "border-warning", glow: "shadow-[0_0_35px_0px_var(--warning)]", pulse: true, spin: true },
  offline: { label: "Offline", icon: AlertTriangle, ring: "border-muted-foreground/50", glow: "", pulse: false, spin: false },
  error: { label: "Error", icon: AlertTriangle, ring: "border-danger", glow: "shadow-[0_0_20px_-5px_var(--danger)]", pulse: false, spin: false },
};

// Fixed, deterministic particle positions/delays — never Math.random() at
// render time (that would reshuffle on every re-render and could differ
// between server/client). Purely decorative; carries no state of its own.
const PARTICLES: { top: string; left: string; delay: string; dx: string; dy: string }[] = [
  { top: "10%", left: "50%", delay: "0s", dx: "6px", dy: "-4px" },
  { top: "25%", left: "85%", delay: "0.4s", dx: "-5px", dy: "6px" },
  { top: "50%", left: "92%", delay: "0.8s", dx: "-6px", dy: "-5px" },
  { top: "80%", left: "78%", delay: "1.2s", dx: "5px", dy: "6px" },
  { top: "90%", left: "45%", delay: "1.6s", dx: "-4px", dy: "-6px" },
  { top: "75%", left: "12%", delay: "2.0s", dx: "6px", dy: "4px" },
  { top: "45%", left: "6%", delay: "0.6s", dx: "-5px", dy: "-4px" },
  { top: "18%", left: "20%", delay: "1.4s", dx: "4px", dy: "5px" },
];

export interface AiOrbProps {
  state: AiOrbState;
  size?: "sm" | "lg";
  /** Optional. When provided, the orb becomes a real, keyboard-accessible
   * button that calls this while idle ("stopped"). Omitted = unchanged,
   * non-interactive `role="status"` display (see file header comment). */
  onActivate?: () => void;
}

// Global JARVIS-style assistant — forwardRef (additive, backward
// compatible: every existing non-ref caller's output is byte-identical)
// so the global hologram overlay can auto-focus the orb's own button the
// instant it opens, the same way the old dialog auto-focused its "Start
// Voice Command" button — without duplicating that button, since the orb
// itself IS the start affordance now.
export const AiOrb = React.forwardRef<HTMLButtonElement, AiOrbProps>(function AiOrb({ state, size = "lg", onActivate }, ref) {
  const meta = STATE_META[state];
  const Icon = meta.icon;
  const dimension = size === "sm" ? "size-12" : "size-28";
  const iconSize = size === "sm" ? "size-5" : "size-10";
  const isActive = meta.pulse; // governs whether the richer holographic layers render at all
  const interactive = Boolean(onActivate);
  // "error" is a recoverable, stopped-in-practice state (see
  // deriveOrbState above) — clicking it is the actual recovery action
  // (calling the same onActivate as "stopped" retries, which clears the
  // underlying errorMessage on a fresh startConversation() call). Making
  // it permanently disabled instead would leave no way to recover short
  // of closing and reopening the whole overlay.
  const canActivate = interactive && (state === "stopped" || state === "error");

  // Step 4 (AI surfaces) — reference-matched face: two blinking eyes (every
  // state except offline/error, same "stay calm" convention the ring below
  // already uses), a gentle idle float while truly idle ("stopped"), and
  // the reference's own literal thinking pulse while "processing"
  // ("Thinking") — see the matching app/globals.css comment for why the
  // other active states keep their own distinct colored pulses instead of
  // being folded into this one.
  const showFace = state !== "offline" && state !== "error";
  const isIdle = state === "stopped";
  const isThinking = state === "processing";

  const orbVisual = (
    <div
      className={cn(
        "relative flex items-center justify-center rounded-full",
        dimension,
        meta.glow,
        "transition-shadow duration-700",
        isIdle && "motion-safe:animate-orb-idle-float",
        isThinking && "motion-safe:animate-orb-think-pulse"
      )}
    >
      {/* Outer counter-rotating holographic ring — only for "live" states;
          idle/offline/muted/error stay calm, matching the directive's
          "avoid excessive glowing/clutter" constraint. */}
      {size === "lg" && isActive && (
        <div
          className={cn(
            "absolute -inset-2 rounded-full border border-dashed",
            meta.ring,
            "opacity-60 motion-safe:animate-orb-rotate-reverse"
          )}
        />
      )}

      {/* Primary ring — stays MOUNTED in every state (never conditionally
          removed) so the stopped <-> listening transition keeps animating
          smoothly via CSS, exactly as before; only its opacity now also
          transitions. UI-match pass — the reference's idle frame (zoomed:
          see this task's own analysis) shows a plain glossy sphere with NO
          visible ring at all, just a soft color halo. True idle
          ("stopped") now fades this ring to fully invisible (opacity-0)
          rather than merely thinning it — closer to the reference than
          the previous low-opacity compromise. offline/muted/error keep a
          faint ring (their own real, distinct signal — the reference
          never depicts those, so there is no evidence to remove them
          too); active states (listening/processing/speaking/
          reconnecting/waking) keep the full ring unchanged. */}
      <div
        className={cn(
          "absolute inset-0 rounded-full bg-gradient-to-br from-accent-soft/60 via-transparent to-transparent",
          isActive ? "border-2" : "border",
          state === "stopped" ? "opacity-0" : isActive ? "opacity-100" : "opacity-40",
          meta.ring,
          meta.pulse && "motion-safe:animate-pulse",
          // Tailwind's default `transition` utility (unlike `transition-colors`)
          // already covers both opacity AND color/border-color — exactly the
          // two property groups this element now animates between states.
          "transition duration-700"
        )}
      />

      {size === "lg" && isActive && (
        <div className="absolute inset-[6%] rounded-full border border-accent/30 motion-safe:animate-orb-rotate-slow" />
      )}

      {/* Drifting particles — decorative only, never implies real audio
          data (see VoiceTranscript/transcript text for that). */}
      {size === "lg" &&
        isActive &&
        PARTICLES.map((p, i) => (
          <span
            key={i}
            className="absolute size-1 rounded-full bg-accent motion-safe:animate-orb-particle-drift"
            style={
              {
                top: p.top,
                left: p.left,
                animationDelay: p.delay,
                "--orb-particle-x": p.dx,
                "--orb-particle-y": p.dy,
              } as React.CSSProperties
            }
          />
        ))}

      {/* Holographic core — radial gradient for depth, breathing glow for
          idle, steady for active states (the ring/particles above carry
          the "busy" signal instead, so the core itself never looks
          frantic). */}
      <div
        className={cn(
          "absolute inset-[15%] rounded-full bg-[radial-gradient(circle_at_35%_30%,var(--primary-foreground)_0%,var(--primary)_55%,var(--accent-foreground)_100%)] shadow-popover",
          !isActive && state !== "offline" && state !== "error" && "motion-safe:animate-orb-breathe"
        )}
      />
      {/* Step 4 — reference's blinking-eyes face (reference: .orb i /
          @keyframes eyes). Positioned by % so it scales at both sm/lg;
          stacks above the core (DOM order) but below the Icon badge,
          which stays rendered on top for its own state-specific meaning
          (mic/muted/error/etc.) — the eyes add identity/liveliness, they
          don't replace the existing semantic icon. */}
      {showFace && (
        <>
          <span
            className="absolute left-[33%] top-[36%] z-[5] h-[28%] w-[13%] rounded-md bg-primary-foreground shadow-[0_0_6px_var(--primary-foreground)] motion-safe:animate-orb-blink"
            aria-hidden="true"
          />
          <span
            className="absolute right-[33%] top-[36%] z-[5] h-[28%] w-[13%] rounded-md bg-primary-foreground shadow-[0_0_6px_var(--primary-foreground)] motion-safe:animate-orb-blink"
            aria-hidden="true"
          />
        </>
      )}
      <Icon className={cn("relative z-10 text-primary-foreground", iconSize, meta.spin && "motion-safe:animate-spin")} />
    </div>
  );

  if (interactive) {
    return (
      <div className="flex flex-col items-center gap-2">
        <button
          ref={ref}
          type="button"
          onClick={canActivate ? onActivate : undefined}
          disabled={!canActivate}
          aria-label={`Permaweld AI: ${meta.label}${canActivate ? (state === "error" ? ". Click to try again." : ". Activate to start listening.") : ""}`}
          className={cn(
            "rounded-full",
            canActivate ? "cursor-pointer" : "cursor-default",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-background"
          )}
        >
          {orbVisual}
        </button>
        {size === "lg" && <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{meta.label}</p>}
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center gap-2" role="status" aria-label={`Permaweld AI: ${meta.label}`}>
      {orbVisual}
      {size === "lg" && <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{meta.label}</p>}
    </div>
  );
});
