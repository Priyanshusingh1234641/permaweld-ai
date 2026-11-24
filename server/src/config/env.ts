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
// MASTER TASK v4, Phase 5 — GeM Chrome Extension. "CORS locked to the
// extension": a chrome-extension:// origin is never allowed by default
// (not even in dev) — only this ONE exact origin, built from the real
// extension ID the owner notes from chrome://extensions after loading
// it unpacked (a dev-loaded extension's ID is only known once loaded,
// so it can never be hardcoded here; a value-less name in .env.example
// only, like every other secret/config in this codebase).
function gemExtensionOrigin(): string | null {
  const id = process.env.GEM_EXTENSION_ID;
  return id && id.trim() ? `chrome-extension://${id.trim()}` : null;
}

function resolveCorsOrigins(): string[] | false {
  const extensionOrigin = gemExtensionOrigin();
  const withExtension = (origins: string[]): string[] => (extensionOrigin ? [...origins, extensionOrigin] : origins);

  const list = process.env.CORS_ALLOWED_ORIGINS;
  if (list && list.trim()) {
    return withExtension(
      list
        .split(",")
        .map((o) => o.trim())
        .filter(Boolean)
    );
  }
  const legacy = process.env.WEB_ORIGIN;
  if (legacy && legacy.trim()) {
    return withExtension([legacy.trim()]);
  }
  if (!isProd) {
    return withExtension(["http://localhost:5173", "http://localhost:3000"]);
  }
  return extensionOrigin ? [extensionOrigin] : false;
}

export type LoginEmailCodeMode = "off" | "new_device" | "every_login";

// Email-code login verification. Default/unset/unrecognized is "off" —
// same fail-safe posture as resolveCorsOrigins() above (an unrecognized
// value degrades to the safest existing behavior, never a crash and
// never an accidental escalation to a stricter mode nobody asked for).
function resolveLoginEmailCodeMode(): LoginEmailCodeMode {
  const raw = (process.env.LOGIN_EMAIL_CODE_MODE || "off").trim().toLowerCase();
  if (raw === "off" || raw === "new_device" || raw === "every_login") return raw;
  console.warn(`[env] Unrecognized LOGIN_EMAIL_CODE_MODE "${raw}" — falling back to "off".`);
  return "off";
}

export const env = {
  jwtSecret: required("JWT_SECRET"),
  jwtRefreshSecret: required("JWT_REFRESH_SECRET"),
  fastapiUrl: process.env.FASTAPI_URL || "http://127.0.0.1:8000",
  fastapiSharedSecret: required("FASTAPI_SHARED_SECRET"),
  serverPort: Number(process.env.SERVER_PORT || 4000),
  loginEmailCodeMode: resolveLoginEmailCodeMode(),
  // Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md X1,
  // HIGH) — this process previously called app.listen(port) with no host,
  // which binds to every network interface (0.0.0.0), making it reachable
  // from the LAN (and beyond, with port-forwarding) with no TLS in front of
  // it. next-app (next-app/next.config.ts) is this server's only real
  // client and always reaches it via http://localhost:4000 on the same
  // machine (EXPRESS_ORIGIN, confirmed unset in .env) — nothing legitimate
  // needs this process reachable from another host. Default to loopback-
  // only; BIND_HOST is an explicit, deliberate opt-in for anyone who later
  // has a real reason to expose it directly (which should not happen
  // without the TLS layer required by S1).
  serverBindHost: process.env.BIND_HOST || "127.0.0.1",
  corsAllowedOrigins: resolveCorsOrigins(),
  isProd,
};
