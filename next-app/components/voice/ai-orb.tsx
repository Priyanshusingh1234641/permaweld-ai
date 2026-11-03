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

export interface AiOrbProps {
  state: AiOrbState;
  // Live-review fix — "xs" added so the chat message avatar (a 24px inline
  // bubble icon, see components/chat/assistant-avatar.tsx) can use the
  // same real orb instead of a plain icon-on-a-circle. The eyes/ring/core
  // are all already percentage-sized, so this is purely a new dimension
  // entry, no new visual logic.
  size?: "xs" | "sm" | "lg";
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
  const dimension = size === "xs" ? "size-6" : size === "sm" ? "size-12" : "size-28";
  const iconSize = size === "xs" ? "size-3" : size === "sm" ? "size-5" : "size-10";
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
        // Live-review fix — these custom orb-* animations are plain,
        // hand-written CSS classes (see app/globals.css), not Tailwind-
        // registered utilities, so Tailwind's `motion-safe:` variant has
        // no base declaration to wrap and was silently generating no CSS
        // at all for them (confirmed via the compiled stylesheet — the
        // idle float, think-pulse, breathe glow, and blink never
        // animated, in any state, this whole time). Each of these plain
        // classes already has its own `@media (prefers-reduced-motion:
        // reduce)` override in globals.css, so dropping the redundant
        // `motion-safe:` prefix here is the actual fix, not a regression
        // in reduced-motion support.
        isIdle && "animate-orb-idle-float",
        isThinking && "animate-orb-think-pulse"
      )}
    >
      {/* MASTER TASK v2, Part D.5 — the reference's orb is a plain glossy
          sphere with a single soft ring, no outer dashed counter-rotating
          ring or inset rotating ring (both removed below too) — this is
          the one ring the reference actually has, kept for its real
          functional purpose (listening/speaking/error state), unlike the
          decorative-only layers that were removed. */}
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

      {/* MASTER TASK v2, Part D.5 — fixed purple gradient core, exact
          colours/stops from reference/tally-ai-dashboard.html's .orb
          (radial-gradient(circle at 32% 28%, #b1aeff 0%, #6c64ff 38%,
          #3b2fd6 75%, #281ca5 100%)) plus its own box-shadow — a
          deliberately fixed identity, not theme-token-driven, so the orb
          reads the same regardless of light/dark or which page's
          .ai-workspace scope it's in (same reasoning --ai-accent already
          uses for the floating trigger button). Idle breathing glow kept
          (motion-safe, respects prefers-reduced-motion) — the gradient
          itself doesn't need to change for that, only its shadow pulses. */}
      <div
        className={cn(
          "absolute inset-[15%] rounded-full",
          !isActive && state !== "offline" && state !== "error" && "animate-orb-breathe"
        )}
        style={{
          background: "radial-gradient(circle at 32% 28%, #b1aeff 0%, #6c64ff 38%, #3b2fd6 75%, #281ca5 100%)",
          boxShadow:
            "0 0 0 5px rgba(106,99,255,.12), 0 0 28px rgba(90,85,242,.5), inset -4px -6px 12px rgba(20,10,90,.5), inset 3px 4px 8px rgba(255,255,255,.35)",
        }}
      />
      {/* Step 4 — reference's blinking-eyes face (reference: .orb i /
          @keyframes eyes). Positioned by % so it scales at both sm/lg;
          stacks above the core (DOM order) but below the Icon badge,
          which stays rendered on top for its own state-specific meaning
          (mic/muted/error/etc.) — the eyes add identity/liveliness, they
          don't replace the existing semantic icon. */}
      {/* Live-review fix — the reference orb (reference/tally-ai-dashboard.
          html's .orb) is ALWAYS just the gradient sphere + two eye bars,
          in every one of its own states — it never swaps in a semantic
          icon. Our own Icon used to render unconditionally, on top of the
          eyes (z-10 vs the eyes' z-5), in every state — so "Speaking"
          showed a white Volume2 glyph, "Muted" a MicOff glyph, etc.,
          reading as exactly the bug report's "white icon glyph instead
          of the reference orb." State is now conveyed the same way the
          reference conveys it: ring color + glow + pulse only. The Icon
          is kept ONLY for offline/error — the two states that already
          have no face (showFace is false there) because they are
          structural/error conditions the reference itself never depicts,
          so there is no eyes-only reference look to match in the first
          place, and some visual signal is still needed. */}
      {showFace ? (
        <>
          <span
            className="absolute left-[33%] top-[36%] z-[5] h-[28%] w-[13%] rounded-md bg-primary-foreground shadow-[0_0_6px_var(--primary-foreground)] animate-orb-blink"
            aria-hidden="true"
          />
          <span
            className="absolute right-[33%] top-[36%] z-[5] h-[28%] w-[13%] rounded-md bg-primary-foreground shadow-[0_0_6px_var(--primary-foreground)] animate-orb-blink"
            aria-hidden="true"
          />
        </>
      ) : (
        <Icon className={cn("relative z-10 text-primary-foreground", iconSize, meta.spin && "motion-safe:animate-spin")} />
      )}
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
        {size === "lg" && <p className="text-xs font-medium tracking-wide text-muted-foreground">{meta.label}</p>}
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center gap-2" role="status" aria-label={`Permaweld AI: ${meta.label}`}>
      {orbVisual}
      {size === "lg" && <p className="text-xs font-medium tracking-wide text-muted-foreground">{meta.label}</p>}
    </div>
  );
});
