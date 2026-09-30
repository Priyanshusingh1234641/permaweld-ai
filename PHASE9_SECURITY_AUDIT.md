# PHASE9_SECURITY_AUDIT.md — Part 13

No secret values appear anywhere in this document — only key *names* and
pass/fail results.

## JWT authentication

`server/src/auth/jwt.ts` — HS256, two separate secrets (`JWT_SECRET` for
access + password-reset tokens, `JWT_REFRESH_SECRET` for the refresh
token) — correctly separated, so a leaked access token cannot be used to
mint a new refresh token. Access token: 15 min expiry. Refresh token: 7
days, `httpOnly` + `sameSite: strict` cookie, never readable by page JS in
either frontend. **Live-verified this session**: an expired token → 401;
`/api/auth/refresh` with no cookie → 401; logout → 200 (clears the
cookie).

## Role authorization

Every `agent_core_*` route and every sensitive Express-only route
(`admin`, `settings`) is `md`-gated at **two independent layers** (Express
`requireRole`/inline `requireMd`, then FastAPI's own re-check of the
`role` Express forwards) — confirmed by direct source read this session,
not assumed from prior phases' reports. **Live-verified this session**:
`desk1` → 403 on `/agent-core/operations/health`, `/agent-core/operations/
kill-switch/activate`, and `/agent-core/approvals/{id}/approve`.

## 401 / 403 behavior

Consistent across every tested endpoint: missing/invalid/expired token →
401; valid token, wrong role → 403; valid token, correct role → 200. No
endpoint found this session that returns 200 for an unauthorized caller,
and no endpoint found that returns a generic 500 in place of a 401/403
(the one known *different* class of bug — a real status code silently
collapsing to 500 — was found and fixed in Phase 7, for
`agentCoreTest.routes.ts`'s error forwarding; re-verified not regressed).

## Frontend route protection

Both frontends: UI-level only, explicitly not trusted as the real gate —
see `ROLE_ACCESS_MATRIX.md`. `next-app/`'s `AuthGuard`/`RequireRole` and
`web/`'s `ProtectedRoute`/`RoleRoute` both redirect but neither prevents a
direct, unauthenticated API call from succeeding — confirmed by the live
401/403 tests above, run without touching either frontend.

## Backend authorization

The real gate, confirmed above. No endpoint was found this session that
relies on the frontend having hidden a button as its only protection.

## Approval / Kill Switch authorization

Both re-verified live this session (Part 11/12): unauthorized approval
attempt blocked (403 at the API, state never changes), unauthorized
execution blocked (`not_approved`, 400), forbidden action type blocked
both before and after an approval is executed, kill switch change blocked
for `desk1` (403), full audit trail present for every state-changing
action.

## Sensitive data exposure

- `server/src/routes/settings.routes.ts` masks every secret-shaped `.env`
  key (`TWILIO_AUTH_TOKEN`, `GREENAPI_TOKEN`, `WHATSAPP_APIKEY`,
  `GMAIL_APP_PASSWORD`) before returning it — confirmed by source read,
  `mask()` applied unconditionally for keys in `SECRET_KEYS`.
- `admin.routes.ts`'s `/users` list strips the password hash before
  returning (`{role, name, desk}` only, no `password`/`hashAlg` field) —
  confirmed by source read.
- No hardcoded secret, API key, or credential found anywhere in
  `next-app/` source (grepped for common patterns this session — none
  found) or in any tracked file — `.env`/`.env.*`/`credentials.json` are
  all `.gitignore`d.

## Error messages

FastAPI's `app = FastAPI(title=...)` has no `debug=True` — Starlette's
default unhandled-exception response is a generic 500 with no stack trace
to the client (confirmed by source read; not independently triggered live
this session to avoid manufacturing a real 500 against a live process
unnecessarily). Express's generic `errorHandler` returns `{error:
message}` — the *message* text, not a stack trace, but this can still leak
an internal detail (e.g. a raw exception string) depending on what
`next(err)` was called with; this is pre-existing, unchanged behavior, not
a new finding.

## Secrets in frontend

Neither frontend's bundled client code embeds any secret — the access
token (not a secret in the credential sense; a short-lived session token)
lives only in memory in both, never `localStorage`. `FASTAPI_SHARED_SECRET`
never leaves the Express process (used only in `pyClient.ts`'s outgoing
header, server-side).

## Environment variables

`.env` at the repo root holds all secrets (18 keys, listed in
`PRODUCTION_CONFIGURATION_AUDIT.md` by name only). Gitignored, confirmed.
No `.env` file exists inside `next-app/` or `web/` — both only need
`EXPRESS_ORIGIN`/`VITE_*`-style non-secret config, and even that is
optional (defaults work for local dev).

## New findings this phase (flagged, not silently fixed — see Part 19 policy)

1. **`data_entry` and `alerts` routers have no role restriction beyond
   authentication** — any of the 5 roles can write to any desk's
   sales/billing/tender/stock/outstanding data. This matches the legacy
   Streamlit app's own design (confirmed by comments in `stock.routes.ts`
   referencing `login_dashboard.py`'s unrestricted pages) — not introduced
   by any of the 9 phases, and not a "confirmed bug with a minimal fix"
   under Part 19's policy (it's a business policy question — should desk1
   be able to write desk3's outstanding data? — not a code defect).
   Recommend an explicit decision, not a silent change.
2. **Express's CORS is pinned to a single origin** (`env.webOrigin`,
   defaulting to the Vite dev URL) — appropriate for the current
   same-origin-rewrite-proxy architecture (`next-app/` never calls Express
   cross-origin), but will need a real production domain value before
   deployment. See `PRODUCTION_CONFIGURATION_AUDIT.md`.

## Summary

| Check | Result |
|---|---|
| Unauthenticated → 401 | ✅ every endpoint tested |
| Wrong role → 403 | ✅ every endpoint tested, both API layers |
| Authorized → 200 | ✅ |
| Kill Switch unauthorized → 403 | ✅ |
| Approval permissions unaffected by other phases' changes | ✅ |
| Secrets masked/excluded from API responses | ✅ (spot-checked: settings, admin) |
| No hardcoded secrets in frontend source | ✅ |
| No stack traces in API error responses | ✅ (FastAPI default; Express returns message text only) |
