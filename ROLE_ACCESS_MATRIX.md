# ROLE_ACCESS_MATRIX.md — Part 6

5 real roles, read from `users.json`, none invented (cross-checked against
`server/src/auth/users.ts` and every `requireRole(...)` call in
`server/src/routes/*.ts` this phase): `md`, `desk1`, `desk2`, `desk3`,
`desk4`.

## Frontend hiding vs. backend authority — verified, not assumed

Both frontends (`web/`'s `RoleRoute`, `next-app/`'s `RequireRole`) only
hide navigation/redirect; **every** live-verified 403 this phase (Part 5,
10-13) came from the Express `requireRole` middleware or an inline
`requireMd` check, re-checked independently again at the FastAPI layer for
every `agent_core_*` router. A user with dev tools open and a role's own
valid JWT gets the same 403 the UI would have prevented them from
navigating to — confirmed live this phase for `desk1` against
`/agent-core/operations/health` and `/agent-core/operations/kill-switch/activate`.

## Page access by role (`web/`, 27 pages — from `App.tsx`)

| Role | Pages accessible |
|---|---|
| `md` | All 27 |
| `desk1` | Sales, Quotation, Invoices, Visit Tracker, Doc Reader, Gmail, Search, Alerts, Data Entry |
| `desk2` | Tender, Quotation, Doc Reader, Gmail, Search, Alerts, Data Entry |
| `desk3` | Accounts, Doc Reader, Gmail, Search, Alerts, Data Entry |
| `desk4` | Stock Intelligence, Alerts, Data Entry |

(Alerts and Data Entry have no role array in `Sidebar.tsx` → every role
gets them, confirmed live at the API layer too — see
`PHASE9_API_INVENTORY.md`.)

## Page access by role (`next-app/`, 8 pages)

| Role | Pages accessible |
|---|---|
| `md` | All 8 (Dashboard, AI Command Center + detail, Automation Center, Approval Center + detail, Insights, Login works for all, no role check) |
| `desk1`-`desk4` | Login only — every other page redirects to `/unavailable`, because every API behind it is `md`-only at the backend (verified, not a frontend choice) |

## MD-specific capabilities (verified live this phase)

| Capability | Endpoint | Verified |
|---|---|---|
| View/approve/reject/execute approvals | `/api/agent-core/approvals/*` | Live: full lifecycle re-run this phase (Part 11), `desk1` blocked with 403 on approve |
| Activate/deactivate Kill Switch | `/api/agent-core/operations/kill-switch/*` | Live: `desk1` → 403; `md` → 200, audited |
| View automation health/status | `/api/agent-core/operations/*` | Live: `desk1` → 403; `md` → 200 |
| Manage users, view login history | `/api/admin/*` | Inline `requireMd`, not just router-level — verified in source (Part 2/13) |
| View/edit notification secrets | `/api/settings/*` | Inline `requireMd`, secrets masked in response |

## Roles with NO agent_core/automation access at all

`desk1`-`desk4` cannot reach any `agent_core_*` endpoint for any purpose —
confirmed by reading every `agentCore*.routes.ts` file's router-level
`requireRole("md")`. This is a deliberate, unchanged-since-Phase-6 design
(`APPROVAL_ARCHITECTURE_AUDIT.md`'s own reasoning: `md` is the only role
with cross-desk administrative authority) — not a gap.

## Roles with write access but no extra scoping (flagged, not fixed)

`data_entry` (any role can write any desk's sales/billing/tender/stock/
outstanding entries) and `alerts` (any role, read-only) — see
`PHASE9_API_INVENTORY.md` and `PHASE9_SECURITY_AUDIT.md` for the
"intentional design vs. worth reviewing" discussion. Not changed this
phase — this is an audit finding, not a bug with a minimal fix (Part 19's
policy explicitly excludes broad policy questions like this).
