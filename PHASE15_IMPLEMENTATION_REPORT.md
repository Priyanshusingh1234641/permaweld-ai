# Phase 15 — Implementation Report

Full user journey, UX & feature discoverability audit, across 10 parts. Companion documents: `PHASE15_ROLE_JOURNEY_AUDIT.md`, `PHASE15_FEATURE_DISCOVERABILITY_AUDIT.md`, `PHASE15_ROUTE_COMPLETENESS_MATRIX.md`, `PHASE15_DASHBOARD_UX_AUDIT.md`, `PHASE15_SMART_FEATURE_CONSOLIDATION.md`, `PHASE15_VOICE_DISCOVERABILITY_AUDIT.md`, `PHASE15_USER_JOURNEY_ISSUE_MATRIX.md`, `PHASE15_TEST_REPORT.md`, `PHASE15_KNOWN_LIMITATIONS.md`.

## Audit first, then implement — what was actually built

Every implemented change below traces to a specific, evidenced finding in a companion document; nothing was added speculatively. All 8 items were classified **SAFE NOW** per the phase's own Step 3 rule (UI/navigation only, no new business rule, no new permission, no data-authority change) before being written.

1. **Role-aware navigation** (`nav-config.ts`, `sidebar.tsx`, `command-bar.tsx`) — added a `roles: Role[]` field to every one of 44 `NavItem`s, independently re-verified against each destination page's own `RequireRole allow={...}` (not trusted from any automated pass). New `getVisibleNavGroups(role)` filters the sidebar and Cmd-K palette to what a role can actually open; backend/page-level authorization is completely unchanged underneath. Fixes the phase's single largest finding: before this, all 44 items were shown to every role. See `PHASE15_ROLE_JOURNEY_AUDIT.md`.
2. **Stale `ROLE_HOME` fix** (`stores/auth-store.ts`) — desk3 → `/outstanding`, desk4 → `/stock` (both were `/data-entry`, a Batch-2 mapping never updated once each role got its own domain page).
3. **Role-blind root redirect fix** — deleted `app/page.tsx` (a Server Component unconditionally `redirect()`ing every visitor to md-only `/dashboard`); added `app/(dashboard)/page.tsx`, which lives behind the same `AuthGuard` every dashboard page uses and redirects via `ROLE_HOME[user.role]` once a session is confirmed.
4. **Login 429-vs-401 message fix** (`app/login/page.tsx`) — a rate-limited login attempt now shows an honest "too many attempts" message instead of the generic "invalid username or password," which previously misled a correctly-typed-but-locked-out user.
5. **Shared `useLogout()` hook** (new `hooks/use-logout.ts`) — consolidates 3 duplicate logout implementations (Sidebar, TopBar, Unavailable page) and adds the one thing all 3 were missing: `queryClient.clear()`. Without it, a second user logging in on the same browser tab shortly after the first logged out could see a query cached under the same key still holding the first user's data.
6. **Command Center → Historical Intelligence cross-link** — the snapshot-delta section had no path to the fuller trend view computing related data.
7. **Command Center → Recommendations cross-link** — the "Important Actions" section is a curated subset of the same feed with no link to the full one.
8. **Voice "What can I say?" panel** (new `components/voice/voice-help.tsx`, new `getAvailableVoiceIntents()` export in `lib/voice/command-intents.ts`) — a proactive, role-filtered, collapsed-by-default list of every voice command the current role can actually use, replacing the prior reactive-only, role-blind static suggestion list as the primary discoverability surface (that static list remains, unchanged, as a secondary aid on a failed match — see `PHASE15_VOICE_DISCOVERABILITY_AUDIT.md` for why it wasn't also converted this phase).

## Deferred — NEEDS PRODUCT DECISION (documented, not implemented)

- **"Daily Briefing" naming collision** — three UI surfaces (Main Dashboard, Command Center, `/daily-intelligence`) each use the literal label "Daily Briefing"; two show identical deterministic data, one shows genuinely different LLM-generated content. Two concrete renaming options are proposed in `PHASE15_SMART_FEATURE_CONSOLIDATION.md`; picking one requires a product decision this audit should not make unilaterally, even though the eventual fix is a one-line label change.

## Deferred — CRITICAL, out of scope (documented, not implemented)

- **Total Outstanding dual calculation path** — Main Dashboard's `/api/overview` computes its own Total Outstanding via `smart_accounts.load_outstanding()`, a separate code path from Command Center's authoritative `agent_core.outstanding_intelligence` service. Verified by direct source inspection this phase (`PHASE15_DASHBOARD_UX_AUDIT.md`). Not touched — this is a business-calculation change explicitly out of Phase 15's scope. Recommended as the top Phase 16 candidate: point `/api/overview` at the same authoritative service.

## Data authority verification

No code in any of the 8 implemented items reads, computes, or displays a business figure differently than before. Items 1-5 and 8 are pure UI/routing/session-lifecycle logic; items 6-7 are additive `<Link>` elements to already-existing, already-authorized pages. The CRITICAL Total Outstanding finding was investigated (to confirm and precisely describe it) but its code was not touched. The OutstandingAgent-only rule, the Stock quantity/value REAL/STALE separation, and the "customer names are not identity keys" rule were never at risk this phase.

## Role security verification

No new role constant was created; `ALL_DESK_ROLES` in `nav-config.ts` is a literal copy of the same 5-role array Alert Center/History's own `RequireRole allow={...}` already used. Every nav item's `roles` value was copied from — never invented for — its destination page's own real gate. The nav-filtering change only affects what renders; it was live-verified this phase (fresh Express + FastAPI servers, minted test JWTs) that `/api/admin/users` and `/api/outstanding-intelligence/current` still correctly return 401 (no token), 403 (wrong role), and 200 (correct role) — identical to before this phase, since no Express or FastAPI route file was touched.

## Automation safety

No code sends a real email, writes to Tally, creates a user, resets a password, or modifies a business record. No new automated action, threshold, or scheduled job was added.

## Files created

```
next-app/hooks/use-logout.ts
next-app/components/voice/voice-help.tsx
next-app/app/(dashboard)/page.tsx

next-app/tests/sidebar.test.tsx
next-app/tests/command-bar.test.tsx
next-app/tests/login-page.test.tsx
next-app/tests/use-logout.test.ts
next-app/tests/voice-help.test.ts
next-app/tests/voice-help-component.test.tsx
next-app/tests/root-redirect-page.test.tsx

PHASE15_ROLE_JOURNEY_AUDIT.md
PHASE15_FEATURE_DISCOVERABILITY_AUDIT.md
PHASE15_ROUTE_COMPLETENESS_MATRIX.md
PHASE15_DASHBOARD_UX_AUDIT.md
PHASE15_SMART_FEATURE_CONSOLIDATION.md
PHASE15_VOICE_DISCOVERABILITY_AUDIT.md
PHASE15_USER_JOURNEY_ISSUE_MATRIX.md
PHASE15_IMPLEMENTATION_REPORT.md
PHASE15_TEST_REPORT.md
PHASE15_KNOWN_LIMITATIONS.md
```

## Files modified

```
next-app/components/layout/nav-config.ts       (+roles field on every NavItem, +ALL_DESK_ROLES, +getVisibleNavGroups)
next-app/components/layout/sidebar.tsx         (role-filtered nav, shared useLogout)
next-app/components/layout/command-bar.tsx     (role-filtered search results)
next-app/components/layout/topbar.tsx          (shared useLogout)
next-app/stores/auth-store.ts                  (ROLE_HOME fix: desk3→/outstanding, desk4→/stock)
next-app/app/login/page.tsx                    (429 vs 401 message)
next-app/app/unavailable/page.tsx              (shared useLogout)
next-app/app/(dashboard)/command-center/page.tsx (+2 cross-links)
next-app/lib/voice/command-intents.ts          (+Role import, +getAvailableVoiceIntents)
next-app/components/voice/voice-assistant.tsx  (+VoiceHelp panel)
next-app/tests/role-home.test.ts               (updated for the ROLE_HOME fix)
next-app/tests/nav-config.test.ts              (+13 tests for roles/getVisibleNavGroups)
```

## Files deleted

```
next-app/app/page.tsx   (replaced by next-app/app/(dashboard)/page.tsx)
```

No file under `agent_core/`, `fastapi_service/`, `server/`, or `web/` was modified this phase.

## `web/` confirmation

```
$ git status --porcelain -- web
?? web/
```
Untracked directory only — unchanged.

## Git status (report only — no mutation)

No `git init`, `add`, `commit`, or history-modifying command was run this phase. The repository has zero commits (`fatal: your current branch 'main' does not have any commits yet`), unchanged from before this phase — not something this phase created or altered.
