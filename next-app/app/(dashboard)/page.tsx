"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { useAuthStore, ROLE_HOME } from "@/stores/auth-store";

// Phase 15 — User Journey Audit finding: the bare "/" used to be a Server
// Component that unconditionally redirect()'d to "/dashboard" regardless
// of who was visiting. Since "/dashboard" is md-only, any authenticated
// desk1-4 user landing on the site root (a bookmark, a typed bare domain)
// was sent to /dashboard and immediately bounced again to /unavailable —
// a confusing double-redirect to a "not available for your role" screen
// instead of their own home page. Living inside the (dashboard) route
// group means this page renders behind the same AuthGuard every other
// dashboard page already uses (see app/(dashboard)/layout.tsx) — by the
// time this component's body runs, AuthGuard has already confirmed a real
// session and redirected unauthenticated visitors to /login itself, so
// `user` here is guaranteed non-null. This reuses the exact ROLE_HOME map
// app/login/page.tsx already redirects to post-login — no new destination,
// no new permission, nothing invented.
export default function RootRedirectPage() {
  const user = useAuthStore((s) => s.user);
  const router = useRouter();

  React.useEffect(() => {
    if (user) router.replace(ROLE_HOME[user.role] ?? "/dashboard");
  }, [user, router]);

  return null;
}
