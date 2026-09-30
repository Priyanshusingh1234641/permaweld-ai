# Phase 15 — User Journey Issue Matrix (Parts 6, 8, 9)

Master severity classification for every finding across the phase. Severity: **CRITICAL** (data-authority/security-adjacent, deferred), **HIGH** (real confusing/broken behavior, fixed this phase), **MEDIUM** (real but minor, fixed or documented), **LOW** (cosmetic/theoretical, documented only), **NO ISSUE** (checked, found correct).

## Part 8 — End-to-end journey trace: LOGIN → ROLE DETECTION → DASHBOARD → NAV → FEATURE DISCOVERY → DATA LOADING → ERROR HANDLING → UNAUTHORIZED ACCESS → LOGOUT

| Stage | Finding | Severity | Status |
|---|---|---|---|
| LOGIN | 429 (rate-limited) rendered identically to 401 (wrong password) — `"Invalid username or password"` shown even when the real cause was rate-limiting, misleading a locked-out-but-correct user into thinking their password is wrong. | MEDIUM | **Fixed** — `app/login/page.tsx` now checks `ApiError.status === 429` and shows an honest rate-limit message. |
| LOGIN → ROLE DETECTION → DASHBOARD | `ROLE_HOME` sent desk3/desk4 to the shared Data Entry page instead of their own real Outstanding/Stock pages (stale Batch-2 mapping, both pages have existed for phases). | HIGH | **Fixed** — `stores/auth-store.ts`. |
| Bare "/" → DASHBOARD | Role-blind server redirect sent every visitor to `/dashboard` (md-only); any desk role hitting bare root got double-bounced to `/unavailable`. | HIGH | **Fixed** — moved into `(dashboard)` route group, now redirects via `ROLE_HOME`. |
| NAV → FEATURE DISCOVERY | Sidebar and Cmd-K showed all 44 items to every role regardless of permission — authorized items buried in noise; unauthorized items visible but functionally inert. | HIGH | **Fixed** — `getVisibleNavGroups()`, role-filtered sidebar/command-bar. |
| DATA LOADING | Total Outstanding computed via two different code paths (Main Dashboard's own `smart_accounts.load_outstanding()` vs. Command Center's `agent_core.outstanding_intelligence` service) — could silently disagree. | **CRITICAL** | Documented, **not fixed** (business calculation, out of Phase 15 scope). See `PHASE15_DASHBOARD_UX_AUDIT.md`. |
| ERROR HANDLING | Dashboard/Command Center both have real `ErrorState`/skeleton branches per query; no fabricated data shown during load/error. | NO ISSUE | Checked, correct. |
| UNAUTHORIZED ACCESS | Every one of 44 authorized-page role gates independently re-verified; live-verified this phase via real 401/403/200 checks against `/api/admin/users` and `/api/outstanding-intelligence/current`. | NO ISSUE | Checked, correct (see `PHASE15_TEST_REPORT.md`). |
| LOGOUT | 3 duplicate logout call-sites (Sidebar, TopBar, Unavailable page); none cleared the TanStack Query cache — a second user logging in on the same tab shortly after could see the first user's cached data under an identically-keyed query. | HIGH | **Fixed** — consolidated into `hooks/use-logout.ts`, adds `queryClient.clear()`. |

## Part 6 — State consistency (loading / error / empty / stale-data handling)

Audited Main Dashboard, Command Center, and the pages their queries touch (Outstanding, Stock Intelligence, Sales).

| Area | Classification | Notes |
|---|---|---|
| Loading states | **A — consistent** | Every audited page shows a real skeleton/spinner keyed to its own query state, never a blank flash or fabricated placeholder data. |
| Error states | **A — consistent** | `ErrorState` with a real retry callback (`onRetry={() => query.refetch()}`) used uniformly. |
| Empty states | **A — consistent** | No page found rendering an ambiguous blank instead of an explicit "no data" message. |
| Stale-data labeling (REAL vs STALE) | **A — consistent** | `data_quality` badges (`"real"` → `"HIGH"`) present and correctly wired on Command Center's snapshot comparison; Stock's quantity/value REAL/STALE separation (pre-existing, verified unchanged). |

**No Category C (user-confusing) state-handling issue was found** in the pages audited — the one Category C-adjacent issue this phase found (the stale query cache on logout) is a session-lifecycle bug, not a loading/error/empty rendering bug, and is listed under Part 8 above.

## Part 9 — Responsive UI audit

**Live visual/browser testing was NOT performed this phase** — no browser session was available in this environment for interactive viewport testing, and per instruction this is stated plainly rather than fabricated. The findings below are code-level only (Tailwind class inspection), clearly labeled as such, not a substitute for real visual verification.

| Area | Code-level finding | Severity |
|---|---|---|
| Sidebar | No responsive/mobile-adaptive classes (`sm:`/`md:`/`lg:` breakpoints) or viewport-detection logic (`matchMedia`, `innerWidth`) found anywhere in `components/layout/sidebar.tsx` or `topbar.tsx`. The only collapse mechanism is a manual user-triggered toggle (`w-64` ↔ `w-[68px]`), not an automatic narrow-viewport behavior. On a phone-width viewport this would likely consume a large fraction of the screen with no automatic drawer/hamburger fallback — **not visually confirmed**, inferred from the complete absence of responsive classes. | MEDIUM (code-level inference only) |
| Data tables | 7 files under `app/`/`components/` use `overflow-x-auto` around table markup — a real, existing horizontal-scroll safety net for wide tables. | NO ISSUE (code-level) |
| Command Center / Intelligence pages | Use CSS grid/flex utility classes throughout; no fixed-pixel-width containers found that would obviously break reflow. Not visually confirmed. | LOW (code-level inference only) |
| Voice Assistant dialog | Uses the shared `Dialog`/`DialogContent max-w-md` component, the same responsive dialog primitive used elsewhere in the app (already exercised at small viewports by that shared component's own usage). Not visually confirmed. | LOW (code-level inference only) |

**Recommendation for Phase 16 (or a dedicated pass):** perform actual browser-based viewport testing (desktop/tablet/mobile) of the Sidebar, Command Center, and one data-heavy table page before drawing a real conclusion — this phase can only report that no responsive design work exists for the Sidebar at the code level, not what that looks like on an actual device.

## Summary counts

- **CRITICAL: 1** — Total Outstanding dual calculation path (documented, deferred to Phase 16).
- **HIGH: 4** — stale `ROLE_HOME` mapping, role-blind root redirect, unfiltered nav discoverability, missing query-cache clear on logout. All 4 fixed this phase.
- **MEDIUM: 2** — misleading 429-as-401 login message (fixed this phase); Sidebar's complete absence of responsive/mobile-adaptive classes (code-level finding, not visually confirmed, documented for Phase 16).
- **LOW: 2** — Command Center/Intelligence page reflow and the Voice Assistant dialog's small-viewport behavior — both code-level inferences only, not visually confirmed either way.
- **NO ISSUE: 7** — loading states, error states, empty states, and stale-data labeling (Part 6, 4 areas, all Category A/consistent); backend unauthorized-access enforcement (live-verified); Main Dashboard/Command Center error handling; existing table horizontal-scroll safety net (7 files use `overflow-x-auto`).
