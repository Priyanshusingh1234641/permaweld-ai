import type { NextConfig } from "next";

// Same-origin API proxy, mirroring web/vite.config.ts's own dev proxy
// exactly (see PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §3) — the browser
// always talks to whichever dev server it loaded from, which forwards to
// the real Express API server. This avoids any change to Express's
// existing CORS configuration (server/src/index.ts), which is pinned to
// the Vite origin only.
const EXPRESS_ORIGIN = process.env.EXPRESS_ORIGIN || "http://localhost:4000";

// PermaBot upgrade Phase 1, 2026-12-14 — an isolated build directory for
// a SECOND instance of this app.
//
// The live app runs as a long-lived `next start` serving the pre-built
// `.next/`, so a code change here is invisible until it is rebuilt and
// restarted (see the project CLAUDE.md). When staff are online a restart
// is not allowed — and rebuilding `.next/` underneath the running server
// would break the live app for them even without one.
//
// So an end-to-end check of new UI runs against a second instance on
// another port with its own build directory, which is exactly what
// CLAUDE.md's live-test rule prescribes ("a second instance of the app, a
// dev server on different ports, pointed at a copied/seeded directory").
// With NEXT_DIST_DIR unset this is byte-identical to the previous
// behaviour, so the live app is unaffected:
//
//   NEXT_DIST_DIR=.next-e2e npm run build
//   NEXT_DIST_DIR=.next-e2e npx next start -p 3100
const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // Avoid Next.js walking up to the repo root's own package-lock.json (the
  // Vite app's Node dependencies live there too) when resolving the
  // Turbopack workspace root.
  turbopack: { root: __dirname },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${EXPRESS_ORIGIN}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
