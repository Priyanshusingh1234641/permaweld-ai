import { Sparkles } from "lucide-react";
import { cn } from "@/lib/utils/cn";

// Dashboard 3D/motion redesign (Step 4) — extracted out of
// business-ai-chat-panel.tsx so the same avatar/bubble/typing-dots look is
// shared with the restyled VoiceAssistant chat panel, instead of two
// components each defining their own near-identical version. Purely a
// dedup move: AssistantAvatar's own markup/classes are unchanged from the
// original UI-match pass that first introduced it.
export function AssistantAvatar({ className }: { className?: string } = {}) {
  return (
    <span
      className={cn(
        "relative mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-[radial-gradient(circle_at_35%_30%,var(--primary-foreground)_0%,var(--primary)_60%)]",
        className
      )}
    >
      <Sparkles className="size-3 text-primary-foreground" />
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
            className="size-1.5 rounded-full bg-muted-foreground motion-safe:animate-typing-dot"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
    </div>
  );
}
