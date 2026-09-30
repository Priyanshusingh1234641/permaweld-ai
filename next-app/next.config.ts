import type { NextConfig } from "next";

// Same-origin API proxy, mirroring web/vite.config.ts's own dev proxy
// exactly (see PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §3) — the browser
// always talks to whichever dev server it loaded from, which forwards to
// the real Express API server. This avoids any change to Express's
// existing CORS configuration (server/src/index.ts), which is pinned to
// the Vite origin only.
const EXPRESS_ORIGIN = process.env.EXPRESS_ORIGIN || "http://localhost:4000";

const nextConfig: NextConfig = {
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
