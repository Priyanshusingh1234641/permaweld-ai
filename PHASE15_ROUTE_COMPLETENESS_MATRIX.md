# Phase 15, Part 3 — Full Route Completeness Audit

50 real Next.js routes exist (`npm run build` route table, confirmed this phase). 44 have a nav entry (`next-app/components/layout/nav-config.ts`'s `ALL_NAV_ITEMS`); 6 do not. Every route is classified below. Voice intents (`lib/voice/command-intents.ts`) were cross-checked against the same route list — no voice intent targets a route absent from this table.

## Classification key

A = discoverable via a real, role-correct nav item. B = intentionally hidden (a real design reason, not a gap). C = accidentally orphaned (should have a nav entry but doesn't). D = nav points to a route that doesn't exist. E = duplicate navigation (two entries for the same destination). F = unauthorized role exposure.

## Result: 44 × A, 6 × B, 0 × C, 0 × D, 0 × E, 0 × F

**Zero orphans, zero broken nav links, zero duplicate entries, zero unauthorized exposure.** This is the cleanest possible outcome for this audit — the migration from `web/` (tracked across Batches 1-6 and Phases 8-14) evidently maintained route/nav/role correspondence carefully. The dominant finding of this phase was not a broken route but a **discoverability** one (nav showing everything to everyone) — see `PHASE15_ROLE_JOURNEY_AUDIT.md`.

## The 44 "A" routes

Every item in `nav-config.ts`'s 9 groups (Overview, Operations, Accounts, Inventory, Tally, Intelligence, AI & Automation, Communication, Admin) — full list with roles in `PHASE15_FEATURE_DISCOVERABILITY_AUDIT.md`. Each was independently verified this phase against its page's own `RequireRole allow={...}` via direct grep, not inferred.

## The 6 "B" (intentionally hidden) routes

| Route | Why it has no nav entry |
|---|---|
| `/login` | Pre-authentication entry point — showing it in an authenticated sidebar would make no sense. |
| `/unavailable` | The safe fallback `RequireRole` redirects to on a role mismatch — reached only programmatically, never meant to be a destination a user navigates to on purpose. |
| `/_not-found` | Next.js's own reserved 404 boundary, not app-defined. |
| `/agents/[agentId]` | Dynamic detail page reached by clicking an agent from the `/agents` list (which does have a nav entry, "AI Command Center") — correct pattern, not an orphan. |
| `/approvals/[id]` | Same pattern: reached from `/approvals` (nav entry "Approval Center"), not meant to be linked directly. |
| `/` (root) | **Reclassified this phase.** Previously a role-blind server redirect straight to `/dashboard` (a real bug — see `PHASE15_ROLE_JOURNEY_AUDIT.md`); now a smart client redirect to `ROLE_HOME[role]`, living inside the `(dashboard)` route group. Still correctly has no nav entry — it is an entry point, not a destination a signed-in user would navigate to from inside the app. |

## Voice intent cross-check

`VOICE_INTENTS` (`lib/voice/command-intents.ts`) declares 24 non-blocked intents (18 navigation, 6 hybrid query+navigation) plus 6 deliberately `kind: "blocked"` demonstration intents (payment, invoice modification, Tally write, balance modification, purchase execution, WhatsApp/email send — all correctly denied regardless of role, by design, never routed anywhere). Every real (non-blocked) intent's `route` field matches a live route from the table above — no voice intent points at a route that doesn't exist. Full detail in `PHASE15_VOICE_DISCOVERABILITY_AUDIT.md`.

## Method

Cross-referenced three independent sources: (1) `npm run build`'s route table (ground truth for what actually exists), (2) `nav-config.ts`'s `ALL_NAV_ITEMS` (what the sidebar/Cmd-K can link to), (3) each page file's own `RequireRole allow={...}` (what's actually authorized). No route, nav entry, or role value in this matrix was invented or assumed — each was read directly from its source file this phase.
