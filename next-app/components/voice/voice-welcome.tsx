"use client";
import * as React from "react";
import { Sparkles, X } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";
import { useUiStore } from "@/stores/ui-store";
import { ensureSarvamAvailabilityChecked } from "@/stores/voice-store";
import { useVoiceWelcome } from "@/hooks/use-voice-welcome";
import { cn } from "@/lib/utils/cn";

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
  // Sidebar-overlap fix — real, verified defect: this banner's fixed
  // `left-6` sat directly on top of the sidebar's own bottom-left corner
  // (where the collapsed icon rail's profile avatar lives), hiding it for
  // this banner's ~6s display window. Offset past whichever width the
  // sidebar actually has right now (68px collapsed / 256px expanded —
  // see sidebar.tsx) rather than a fixed guess, so the two never overlap
  // in either state.
  const sidebarCollapsed = useUiStore((s) => s.sidebarCollapsed);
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
    // Live-review fix — item 11's "Sarvam is the default engine once a
    // key is configured" check is a real network round-trip
    // (voice-assistant.tsx kicks it off, but this effect fires in the
    // same mount pass and used to call speakWelcome() synchronously,
    // well before that check could possibly resolve — so the welcome
    // greeting always spoke via the stale pre-check "browser" engine
    // regardless of how fast the check itself ran). Awaiting the exact
    // same shared, deduped promise here means the greeting now always
    // reflects the real resolved engine — Sarvam once configured, unless
    // the user has explicitly chosen browser. The banner itself still
    // appears and auto-dismisses on its own timer below, unaffected.
    if (autoGreetingEnabled) {
      void ensureSarvamAvailabilityChecked().then(() => speakWelcome());
    }

    const timer = setTimeout(() => setVisible(false), AUTO_DISMISS_MS);
    return () => clearTimeout(timer);
    // Deliberately keyed only on the user's identity, not on
    // autoGreetingEnabled/speakWelcome — this must fire once at most per
    // real login, never re-run because a preference changed mid-session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.username]);

  if (!visible) return null;

  return (
    // Responsive QA fix — real, verified defect: at narrow (~390px)
    // viewports, a bare `max-w-sm` (384px) positioned `left-6` spans
    // almost the full viewport width and overlaps/blocks the floating
    // mic button at `bottom-6 right-6` (confirmed via Playwright: the
    // button's click was intercepted by this banner's own subtree).
    // The mic button occupies the rightmost ~80px (24px offset + 56px
    // width, size-14) of the viewport — `max-w-[calc(100vw-7rem)]`
    // keeps this banner's right edge (left-6 + its own width) clear of
    // that footprint with a small margin, at any width; `sm:max-w-sm`
    // restores the original fixed width once there is room for both
    // elements comfortably side by side.
    <div
      className={cn(
        "fixed bottom-6 left-6 z-50 flex max-w-[calc(100vw-7rem)] items-start gap-3 rounded-[var(--radius-card)] border border-accent/30 bg-surface p-4 shadow-card animate-page-in sm:max-w-sm",
        // Only shift past the sidebar at sm:+ — below that the existing
        // mobile-safe `left-6`/max-width math (see comment above) already
        // governs, and the sidebar itself has no mobile-collapsed layout
        // of its own yet to coordinate with (a separate, larger gap — see
        // this task's responsive-audit notes, not something this banner
        // fix should try to paper over).
        sidebarCollapsed ? "sm:left-[88px]" : "sm:left-[272px]"
      )}
    >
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
