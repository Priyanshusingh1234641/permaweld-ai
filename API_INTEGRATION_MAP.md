# API_INTEGRATION_MAP.md — Phase 8

Every API the Next.js app (`next-app/`) calls, verbatim endpoint → module →
response shape. Nothing here targets `/api/agent-core-test/*` — see
`PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md` §7 for why.

## Transport

`next-app/next.config.ts` rewrites `/api/:path*` → `http://localhost:4000/api/:path*`
(configurable via `EXPRESS_ORIGIN`). The browser always calls same-origin
`/api/...` against whichever dev server it loaded from (Next.js on :3000 or
Vite on :5173) — no Express CORS change was needed. Live-verified this
phase (§ below): every endpoint below returns the identical status/body
whether called directly against Express (:4000) or through the Next.js
proxy (:3000).

## Auth — `lib/api/auth.ts`

| Function | Endpoint | Notes |
|---|---|---|
| `login` | `POST /api/auth/login` | `{username, password}` → `AuthSession` or `MustResetResponse` |
| `resetPassword` | `POST /api/auth/reset-password` | `{resetToken, newPassword}` → `AuthSession` |
| `refresh` | `POST /api/auth/refresh` | no body, cookie-driven → `AuthSession` or `null` on 401 |
| `logout` | `POST /api/auth/logout` | clears the cookie server-side |

## Dashboard — `lib/api/dashboard.ts`

| Function | Endpoint | Role | Shape |
|---|---|---|---|
| `getOverviewYears` | `GET /api/overview/years` | `md` | `{years: string[]}` |
| `getOverview` | `GET /api/overview?year=` | `md` | `OverviewData` (see `types/dashboard.ts`) |

## Agents — `lib/api/agents.ts`

| Function | Endpoint | Role | Shape |
|---|---|---|---|
| `getAutomationHealth` | `GET /api/agent-core/operations/health` | `md` | `AutomationHealth` — includes the Phase 8 `agent_details` addition on `components.agent_registry.details` |

## Automation — `lib/api/automation.ts`

| Function | Endpoint | Role | Shape |
|---|---|---|---|
| `getAutomationStatus` | `GET /api/agent-core/operations/automation-status` | `md` | `AutomationStatus` |
| `getKillSwitch` | `GET /api/agent-core/operations/kill-switch` | `md` | `KillSwitchStatus` |
| `activateKillSwitch` | `POST /api/agent-core/operations/kill-switch/activate` | `md` | `{reason?}` → `KillSwitchStatus` |
| `deactivateKillSwitch` | `POST /api/agent-core/operations/kill-switch/deactivate` | `md` | `{reason?}` → `KillSwitchStatus` |

## Approvals — `lib/api/approvals.ts`

| Function | Endpoint | Role | Shape |
|---|---|---|---|
| `listApprovals` | `GET /api/agent-core/approvals?state=` | `md` | `{approvals: ApprovalRecord[]}` |
| `getApproval` | `GET /api/agent-core/approvals/:id` | `md` | `ApprovalRecord` |
| `beginReview` | `POST /api/agent-core/approvals/:id/review` | `md` | `{note?}` → `ApprovalRecord` |
| `approveApproval` | `POST /api/agent-core/approvals/:id/approve` | `md` | `{note?}` → `ApprovalRecord` |
| `rejectApproval` | `POST /api/agent-core/approvals/:id/reject` | `md` | `{note?}` → `ApprovalRecord` |
| `executeApproval` | `POST /api/agent-core/approvals/:id/execute` | `md` | `{action_type, idempotency_key?}` → `ActionRecord` |

## Type mirroring discipline

Every file in `next-app/types/` carries a header comment naming the exact
Python source it mirrors (`agent_core/operations/component_health.py`,
`agent_core/approval/approval_models.py`, etc.) and includes only fields
the backend actually returns — verified by direct source inspection, not
guessed from a spec. Three deliberate omissions, each documented in the
type file itself:
- `OverviewData` has no `gross_margin`/`cash_flow` field (the backend
  doesn't compute either).
- `AgentDetail.capabilities` is `string[] | null`, never assumed present
  (`tally_agent` has none).
- `OutstandingDiscrepancyWarning`'s full shape exists in `types/approvals.ts`
  for documentation purposes, but no production component ever receives
  one — see `components/shared/discrepancy-warning.tsx`'s own docstring for
  why (`ApprovalContext` only carries a generic text reference, not the
  structured warning).

## Live verification (Phase 8 Part 30)

Every endpoint above was called through **both** paths — directly against
Express (:4000, replicating Phase 7's own method) and through the Next.js
rewrite proxy (:3000, the path the actual browser app uses — verified with
a real browser too, see `PHASE8_COMPLETION_REPORT.md` §25) — with identical
results:

| Case | Expected | Actual (via :3000) |
|---|---|---|
| No token, `/operations/health` | 401 | **401** |
| `desk1` token, `/operations/health` | 403 | **403** |
| `md` token, `/operations/health` | 200 | **200** |
| `md` token, `/operations/automation-status` | 200 | **200** |
| `md` token, `/approvals` (list) | 200 | **200** |
| `md` token, `/approvals/:id` (detail) | 200 | **200** |
| `md` token, `/overview?year=` | 200 | **200** |
| `desk1` token, `/operations/kill-switch/activate` | 403 | **403** |
