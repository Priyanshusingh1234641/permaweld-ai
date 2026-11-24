"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/auth-store";
import { logout as logoutApi } from "@/lib/api/auth";

// Idle logout (30 minutes) — the real enforcement, unlike server/src/
// routes/auth.routes.ts's own lastActivityAt check on /refresh (defense-
// in-depth only, since a background API call also counts as "activity"
// there). This hook only resets its timer on genuine user interaction
// events, so a tab left open with no input logs out even if something
// else keeps calling the API in the background.
//
// Deliberately does NOT reuse hooks/use-logout.ts's useLogout() — that
// hook calls useQueryClient(), which throws without a QueryClientProvider
// in the tree. This hook is called unconditionally from AuthGuard
// (mounted for every authenticated route, including in test harnesses
// that render AuthGuard on its own, with no QueryClientProvider — see
// tests/auth-guard.test.tsx), so it can't carry that same hard
// dependency. The accepted trade-off: an idle logout does not also clear
// the TanStack Query cache the way a manual "Log out" click does — a
// cleared session plus a redirect to /login is what actually matters
// here, and the cache is scoped to this same now-unauthenticated session
// starting over anyway.
const IDLE_TIMEOUT_MS = 30 * 60 * 1000;
const ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "scroll", "touchstart"] as const;

export function useIdleLogout() {
  const user = useAuthStore((s) => s.user);
  const clearSession = useAuthStore((s) => s.clearSession);
  const router = useRouter();

  React.useEffect(() => {
    if (!user) return;
    let timer: ReturnType<typeof setTimeout>;

    function handleIdle() {
      logoutApi()
        .catch(() => {
          // A failed logout call must not block clearing the local
          // session — the cookie-based server session will simply
          // expire/rotate on its own either way.
        })
        .finally(() => {
          clearSession();
          router.replace("/login");
        });
    }

    function resetTimer() {
      clearTimeout(timer);
      timer = setTimeout(handleIdle, IDLE_TIMEOUT_MS);
    }

    resetTimer();
    ACTIVITY_EVENTS.forEach((event) => window.addEventListener(event, resetTimer, { passive: true }));

    return () => {
      clearTimeout(timer);
      ACTIVITY_EVENTS.forEach((event) => window.removeEventListener(event, resetTimer));
    };
  }, [user, clearSession, router]);
}
