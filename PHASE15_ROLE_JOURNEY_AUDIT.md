# Phase 15, Part 1 — Complete Role Journey Audit

Five real roles exist: `md`, `desk1`, `desk2`, `desk3`, `desk4` (`next-app/types/auth.ts`). **"admin" is not a distinct role** — `ADMIN_ROLES` in `next-app/lib/domain/roles.ts` is `["md"]`, an alias for "md acting on admin-only pages," not a separate account type. No role constant was invented to answer this question; the answer comes straight from `lib/domain/roles.ts`'s existing exports.

## Login destination (ROLE_HOME, `stores/auth-store.ts`)

| Role | Login destination (before this phase) | Login destination (now) |
|---|---|---|
| md | `/dashboard` | `/dashboard` (unchanged) |
| desk1 | `/sales` | `/sales` (unchanged) |
| desk2 | `/tender` | `/tender` (unchanged) |
| desk3 | `/data-entry` | **`/outstanding`** (fixed — see finding below) |
| desk4 | `/data-entry` | **`/stock`** (fixed — see finding below) |

**Finding (fixed):** desk3 and desk4 both landed on the shared Data Entry page after login, a mapping that dates to Batch 2 when neither role had its own domain page yet. Both have had one since (`/outstanding` for desk3's `ACCOUNTS_ROLES`, `/stock` for desk4's `STOCK_ROLES`) and `ROLE_HOME` was simply never updated. Fixed to point at each role's own real, already-authorized page — no new page, no new permission. Locked in by `tests/role-home.test.ts`.

## Bare-root ("/") destination

**Finding (fixed, Part 8/Part 10):** `app/page.tsx` used to be a Server Component that unconditionally `redirect()`'d every visitor — authenticated or not, any role — to `/dashboard`, which is md-only. A desk1-4 user landing on the bare site root (a bookmark, a typed domain, a browser home page) was sent to `/dashboard` and then immediately bounced a second time to `/unavailable`, a confusing double-redirect to a "not available for your role" screen instead of their own home page. Fixed by deleting `app/page.tsx` and adding `app/(dashboard)/page.tsx` — living inside the `(dashboard)` route group means it renders behind the same `AuthGuard` every other dashboard page already uses, so by the time it runs, the session is confirmed and it can safely redirect to `ROLE_HOME[user.role]`. Unauthenticated visitors still land on `/login` via `AuthGuard` itself, unchanged. Locked in by `tests/root-redirect-page.test.tsx` (7 tests, one per role plus a boundary case).

## Per-role visible navigation (after Part 10's role-filtering fix)

Computed directly from `getVisibleNavGroups()` (new export, `nav-config.ts`) against the real, page-verified `roles` array on every nav item — not estimated.

**md** — sees all 9 groups, all 44 items (Overview, Operations, Accounts, Inventory, Tally, Intelligence, AI & Automation, Communication, Admin).

**desk1** — Operations (Data Entry, Sales, Sales Intelligence, Quotations, Invoices, Visits), Intelligence (Doc Reader only), AI & Automation (RAG Search, Alert Center, Alert History), Communication (Gmail). 4 groups, 11 items.

**desk2** — Operations (Data Entry, Quotations, Tender), Intelligence (Doc Reader), AI & Automation (RAG Search, Alert Center, Alert History), Communication (Gmail). 4 groups, 8 items.

**desk3** — Operations (Data Entry), Accounts (P&L, Cash Flow, GST, Outstanding, Salary, Working Capital), Intelligence (Doc Reader), AI & Automation (RAG Search, CA Chat, Alert Center, Alert History), Communication (Gmail). 5 groups, 12 items.

**desk4** — Operations (Data Entry), Inventory (Stock Overview, Stock Movement, Stock Intelligence), AI & Automation (Alert Center, Alert History). 3 groups, 6 items.

## Finding (fixed, Part 1/Part 10 — the phase's central discoverability issue)

**Before this phase, the sidebar and the Cmd-K command palette showed all 44 nav items to every authenticated role, regardless of permission.** A desk1 user could see and click "Admin Users," "Dashboard," "Import Planning," etc. in the sidebar — the click would work exactly as intended (the destination page's own `RequireRole` correctly bounced them to `/unavailable`, and the backend's own `requireRole()` never granted data), so **nothing was ever actually exposed**, but every desk role's navigation was cluttered with items they could never use, and the resulting "not available for your role" bounce reads as a bug even though it is the system correctly protecting itself. This was the single largest discoverability finding of the whole audit: authorized features were fully accessible, but buried in noise, while unauthorized ones were visually present despite being functionally inert.

**Fix:** added a `roles: Role[]` field to every `NavItem`, independently verified against each destination page's own `RequireRole allow={...}` (not trusted from any automated pass — grepped every one of the 44 page files directly). Added `getVisibleNavGroups(role)`, used by both `Sidebar` and `CommandBar`. A role now only ever sees links it can use; the backend and each page's own `RequireRole` remain the actual authorization boundary, completely unchanged. Locked in by `tests/nav-config.test.ts` (+13 tests) and two new files, `tests/sidebar.test.tsx` and `tests/command-bar.test.tsx`.

## Are unavailable features safely blocked?

Yes, in all 44 cases, both before and after this phase's nav change. Every page in `app/(dashboard)/` is wrapped in its own `RequireRole allow={...}`, which mirrors the real backend `requireRole(...)` check exactly (verified in Phase 12/13's own role-permission test suites, re-confirmed by live 401/403/200 checks this phase — see `PHASE15_TEST_REPORT.md`). The nav-filtering fix above is a discoverability improvement layered on top of an already-correct authorization boundary — it does not change what was blocked, only what was shown.

## Were authorized features hard to discover?

Two concrete cases found and fixed:
1. **ROLE_HOME** (above) — desk3/desk4 had a real, authorized, already-built home page they were never routed to.
2. **Root URL** (above) — every desk role had a working, authorized destination they were bounced away from via a role-blind redirect.

No other "authorized but hard to discover" page was found; see `PHASE15_FEATURE_DISCOVERABILITY_AUDIT.md` for the page-by-page pass this conclusion is based on.
