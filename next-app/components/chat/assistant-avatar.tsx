import { cn } from "@/lib/utils/cn";
import { AiOrb } from "@/components/voice/ai-orb";

// Dashboard 3D/motion redesign (Step 4) — extracted out of
// business-ai-chat-panel.tsx so the same avatar/bubble/typing-dots look is
// shared with the restyled VoiceAssistant chat panel, instead of two
// components each defining their own near-identical version.
//
// Live-review fix — was a plain Sparkles icon on a flat gradient circle;
// now the real AiOrb (purple gradient sphere, blinking eyes), always in
// its idle "stopped" state here since a message avatar never reflects
// live conversation state of its own — same visual identity used by the
// header orb, the floating trigger, and Command Deck.
export function AssistantAvatar({ className }: { className?: string } = {}) {
  return (
    <span className={cn("relative mt-0.5 shrink-0", className)}>
      <AiOrb state="stopped" size="xs" />
    </span>
  );
}

// Reference: .dots/@keyframes bounce — the assistant-side "still working"
// bubble, same bb bubble shape a real answer will render into once ready.
// Never shown without a real pending request behind it (both callers only
// render this while their own mutation/turn is actually in flight).
export function TypingDotsBubble() {
  return (
    <div className="flex items-start gap-2">
      <AssistantAvatar />
      <div className="flex items-center gap-1 rounded-2xl rounded-tl-sm border border-border bg-surface-muted/60 px-3 py-2.5">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            // Live-review fix — `.animate-typing-dot` is a plain hand-
            // written CSS class (app/globals.css), not a Tailwind-
            // registered utility, so the `motion-safe:` variant had no
            // base declaration to wrap and silently produced no
            // animation at all; the plain class already has its own
            // reduced-motion override there.
            className="size-1.5 rounded-full bg-muted-foreground animate-typing-dot"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
    </div>
  );
}
