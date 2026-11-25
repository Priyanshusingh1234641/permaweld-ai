"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/auth-store";
import { refresh } from "@/lib/api/auth";
import { useIdleLogout } from "@/hooks/use-idle-logout";

// Client-side session bootstrap + route guard — same approach
// web/src/App.tsx uses (a silent POST /api/auth/refresh on load to restore
// a session from the httpOnly cookie), not a server Proxy: the access
// token lives only in memory by design (see
// PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §2), so there is nothing a
// server-side Proxy could read to know the role ahead of a round trip
// anyway. Backend authorization remains authoritative regardless — this
// only controls what the UI renders, never what the API accepts (Part 5 /
// Part 27).
export function AuthGuard({ children }: { children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const setSession = useAuthStore((s) => s.setSession);
  const router = useRouter();
  const [bootstrapped, setBootstrapped] = React.useState(false);

  // Idle logout (30 min of no real interaction) — the hook itself is a
  // no-op while `user` is null, so this is safe to call unconditionally
  // here regardless of bootstrap state.
  useIdleLogout();

  React.useEffect(() => {
    let cancelled = false;
    // Phase 86 — refresh() can REJECT (a network error, an aborted
    // request, or any other fetch failure short of a plain non-OK HTTP
    // response, which refresh() itself already turns into a resolved
    // `null`) as well as resolve. setBootstrapped(true) below is the
    // ONLY way this component ever leaves its loading-spinner render —
    // without this .catch(), a rejected promise left it spinning forever
    // with no recovery path short of a hard reload (reproduced with a
    // real unhandled-rejection in tests/auth-guard.test.tsx before this
    // fix). A rejection is treated exactly like refresh() resolving
    // null: no session is assumed, bootstrapping still completes, and
    // the existing unauthenticated-redirect effect below sends the user
    // to /login — never silently treated as authenticated.
    refresh()
      .then((session) => {
        if (cancelled) return;
        if (session) setSession(session.accessToken, session.user);
      })
      .catch(() => {
        // Swallowed deliberately: a failed refresh is handled identically
        // to "no session", not surfaced as a crash — see comment above.
      })
      .finally(() => {
        if (!cancelled) setBootstrapped(true);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  React.useEffect(() => {
    if (bootstrapped && !user) router.replace("/login");
  }, [bootstrapped, user, router]);

  if (!bootstrapped || !user) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-background">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-border-strong border-t-primary" />
      </div>
    );
  }

  return <>{children}</>;
}

export function RequireRole({ allow, children }: { allow: string[]; children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const router = useRouter();

  React.useEffect(() => {
    if (user && !allow.includes(user.role)) router.replace("/unavailable");
  }, [user, allow, router]);

  if (!user || !allow.includes(user.role)) return null;
  return <>{children}</>;
}
