import dotenv from "dotenv";
import path from "path";

dotenv.config({ path: path.resolve(__dirname, "../../../.env") });

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Missing required env var: ${name}`);
  return value;
}

const isProd = process.env.NODE_ENV === "production";

// Phase 10.1 CORS fix. Resolution order, most-specific first:
//   1. CORS_ALLOWED_ORIGINS — comma-separated list, the real production
//      knob. No production domain is hardcoded here — an operator sets
//      this to whatever the real deployed frontend origin(s) actually are.
//   2. WEB_ORIGIN — the single-origin variable this codebase used before
//      this fix; honored as-is (as a one-item list) so an existing
//      deployment that already set it keeps working unchanged.
//   3. Development-only fallback (localhost:5173 for `web/`'s Vite dev
//      server, localhost:3000 for `next-app`'s Next dev server) — never
//      used when NODE_ENV=production.
//   4. In production with neither of the above set: `false` (deny every
//      cross-origin request) — a safe failure mode, not a silent
//      wildcard. next-app's own same-origin rewrite proxy
//      (next-app/next.config.ts) means next-app's normal operation is
//      unaffected either way, since the browser never makes a
//      cross-origin request to this server for next-app's own traffic.
function resolveCorsOrigins(): string[] | false {
  const list = process.env.CORS_ALLOWED_ORIGINS;
  if (list && list.trim()) {
    return list
      .split(",")
      .map((o) => o.trim())
      .filter(Boolean);
  }
  const legacy = process.env.WEB_ORIGIN;
  if (legacy && legacy.trim()) {
    return [legacy.trim()];
  }
  if (!isProd) {
    return ["http://localhost:5173", "http://localhost:3000"];
  }
  return false;
}

export const env = {
  jwtSecret: required("JWT_SECRET"),
  jwtRefreshSecret: required("JWT_REFRESH_SECRET"),
  fastapiUrl: process.env.FASTAPI_URL || "http://127.0.0.1:8000",
  fastapiSharedSecret: required("FASTAPI_SHARED_SECRET"),
  serverPort: Number(process.env.SERVER_PORT || 4000),
  corsAllowedOrigins: resolveCorsOrigins(),
  isProd,
};
