"use client";
import * as React from "react";
import { Sparkles, X } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceWelcome } from "@/hooks/use-voice-welcome";

const SESSION_KEY = "permaweld.voice.welcomedThisSession";
const AUTO_DISMISS_MS = 6000;

function hasWelcomedThisSession(): boolean {
  try {
    return window.sessionStorage.getItem(SESSION_KEY) === "true";
  } catch {
    return false; // storage unavailable (private mode etc.) — show the banner rather than silently skip it
  }
}

function markWelcomedThisSession(): void {
  try {
    window.sessionStorage.setItem(SESSION_KEY, "true");
  } catch {
    // ignore — worst case the greeting reappears once more in a storage-restricted browser
  }
}

// Smart Features Phase 6 — mounted exactly once, in
// app/(dashboard)/layout.tsx, alongside CommandBar. This is the ONLY place
// the "auto-speak once per session" side effect runs — see
// hooks/use-voice-welcome.ts's own comment on why that hook itself stays
// side-effect-free. `sessionStorage` (not Zustand) is used deliberately:
// the auth store resets on every full page reload (AuthGuard re-derives
// the session from the refresh-token cookie), so a plain in-memory flag
// would re-trigger the greeting on every reload — sessionStorage survives
// reloads within the same browser tab/session and clears when it ends,
// which is the correct definition of "once per session" here.
export function VoiceWelcome() {
  const user = useAuthStore((s) => s.user);
  const { message, speakWelcome, autoGreetingEnabled } = useVoiceWelcome();
  // Lazy initializer: a synchronous, one-time read of sessionStorage at
  // mount decides the initial (and, via the effect below, only) value —
  // no effect is needed just to "turn the banner on". VoiceWelcome only
  // ever mounts once `user` is already set (AuthGuard renders nothing
  // else until then), so this is safe to read unconditionally here.
  const [visible, setVisible] = React.useState(() => !hasWelcomedThisSession());
  const hasRunSideEffectsRef = React.useRef(false);

  React.useEffect(() => {
    if (!user || hasRunSideEffectsRef.current || !visible) return;
    hasRunSideEffectsRef.current = true;

    markWelcomedThisSession();
    if (autoGreetingEnabled) speakWelcome();

    const timer = setTimeout(() => setVisible(false), AUTO_DISMISS_MS);
    return () => clearTimeout(timer);
    // Deliberately keyed only on the user's identity, not on
    // autoGreetingEnabled/speakWelcome — this must fire once at most per
    // real login, never re-run because a preference changed mid-session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.username]);

  if (!visible) return null;

  return (
    <div className="fixed bottom-6 left-6 z-50 flex max-w-sm items-start gap-3 rounded-[var(--radius-card)] border border-accent/30 bg-surface p-4 shadow-card animate-page-in">
      <Sparkles className="mt-0.5 size-5 shrink-0 text-accent" />
      <div className="flex-1">
        <p className="text-sm font-medium text-foreground">{message}</p>
        {!autoGreetingEnabled && <p className="mt-1 text-xs text-muted-foreground">Voice greeting is off — turn it on in the Voice Assistant panel.</p>}
      </div>
      <button
        onClick={() => setVisible(false)}
        aria-label="Dismiss welcome"
        className="rounded-[var(--radius-control)] p-1 text-muted-foreground hover:bg-surface-muted"
      >
        <X className="size-3.5" />
      </button>
    </div>
  );
}
