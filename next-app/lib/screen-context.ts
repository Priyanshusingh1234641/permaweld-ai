import { ALL_NAV_ITEMS } from "@/components/layout/nav-config";

// Phase 90 — Screen-Aware JARVIS, Step 2. Normalizes the browser's current
// pathname (from Next.js's own usePathname(), which already excludes query
// strings and URL fragments by design) down to a safe, recognized screen
// label before it ever leaves the browser as AI chat context.
//
// The whitelist is nav-config.ts's own ALL_NAV_ITEMS — the SAME real-page
// source already used for nav rendering/RBAC visibility (FULL_MIGRATION_AUDIT.md),
// never a second, separately-maintained route list. An unrecognized path
// (anything not a real nav destination) normalizes to undefined rather than
// passing an arbitrary raw string through — this is what keeps auth tokens,
// customer names in a future dynamic segment, or any other sensitive URL
// data from ever reaching this feature, structurally, not by convention.
const KNOWN_STATIC_PATHS = new Set(ALL_NAV_ITEMS.map((item) => item.href));

// The two known dynamic sub-routes (app/(dashboard)/agents/[agentId] and
// .../approvals/[id]) normalize to their static parent label — never the
// real id, which is exactly the kind of identifying detail this must never
// leak.
const DYNAMIC_PREFIXES: ReadonlyArray<{ prefix: string; label: string }> = [
  { prefix: "/agents/", label: "/agents" },
  { prefix: "/approvals/", label: "/approvals" },
];

export function normalizeScreenContext(pathname: string | null | undefined): string | undefined {
  if (!pathname) return undefined;
  if (KNOWN_STATIC_PATHS.has(pathname)) return pathname;
  for (const { prefix, label } of DYNAMIC_PREFIXES) {
    if (pathname.startsWith(prefix)) return label;
  }
  return undefined;
}
