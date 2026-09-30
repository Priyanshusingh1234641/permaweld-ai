# APPROVAL_ARCHITECTURE_AUDIT.md — Phase 6 Part 1

## Authentication

`server/src/middleware/auth.ts::requireAuth` — verifies a `Bearer` JWT
(`server/src/auth/jwt.ts::verifyAccessToken`, HS256, `env.jwtSecret`,
15-minute access-token expiry, 7-day refresh token). No session store, no
cookie-based session — every authenticated request carries a fresh,
short-lived signed token. This is unchanged by Phase 6; the Approval Engine
reuses it as-is via `requireAuth` on the new route file, exactly like every
prior route.

## Role system

`server/src/auth/users.ts::UserRecord.role: string` — a free-text field,
not a fixed enum, but in practice populated from exactly 5 values found in
`users.json`: `md`, `desk1`, `desk2`, `desk3`, `desk4`. Roles mirror the old
app's per-desk page access (`server/src/middleware/auth.ts`'s own comment:
"mirrors the old app's per-desk sidebar/page access"). No role hierarchy
exists in code — `requireRole(...roles)` is a flat allow-list per route,
not a permission tier system.

## Users

Stored in `users.json` (repo root), loaded via `server/src/auth/users.ts`.
Each record: `password` (bcrypt or legacy sha256), `role`, `name`, `desk`.
6 users currently on file, roles: `desk1`, `desk2`, `desk3` (×2), `desk4`,
`md` (×2) — see `loadUsers()`.

## MD permissions

`md` is the only role found anywhere in this codebase with cross-desk,
administrative authority:
- `server/src/routes/admin.routes.ts::requireMd` — the sole gate for user
  management (create/edit/delete/reset-password), login-history viewing,
  and login-history clearing. Comment in that file: "Only the MD role can
  manage other users / view login history / clear it."
- Phase 5's `agent_core_test.py::_require_md()` — the sole role permitted
  to run `/events/test` and `/workflow/test` (a multi-agent workflow
  touches every agent in the registry, a broader surface than any
  single-agent test endpoint).
- Several individual agent-core-test endpoints are already `md`-only
  (`business_monitoring_agent`, `forecasting_agent`) even where other
  agents allow a desk role too (`financial_agent` → `md`,`desk3`;
  `inventory_agent` → `md`,`desk4`; `sales_intelligence_agent` →
  `md`,`desk1`; `outstanding_agent` → `md`,`desk3`).

## Admin permissions

There is no separate `admin` role in this codebase — `md` fills that role
entirely (see `admin.routes.ts`'s own naming: the file is literally called
"admin routes" and is gated by `requireMd`, treating "admin" and "md" as
the same concept). No second, narrower administrative role was found.

## Activity logging

`agent_core/integrations/activity_logging.py` — `build_activity_log()` /
`persist_activity_log()`, writing to `data/agent_reports/agent_activity_log.json`
(JSON array, append + truncate to the most recent 500 entries — the same
convention `server/src/auth/loginHistory.ts` already established for
`login_history.json`). Every Phase 2-5 test-API endpoint already calls this
after dispatching an agent. Phase 6 reuses it exactly as-is for approval
decisions and execution attempts (see `agent_core_approvals.py::_log()`) —
no new logging mechanism was introduced.

## ApprovalCandidate implementation (Phase 5, unchanged)

`agent_core/approvals/approval_candidate.py::ApprovalCandidate` —
`requires_human_review` and `status` are hard-locked to `True` /
`"pending_review"` in `__post_init__`, and nothing in Phase 5 ever acted on
one. Phase 6 does not modify this dataclass — it wraps it: `ApprovalContext`
(`agent_core/approval/approval_models.py`) captures its fields immutably at
the moment a `MultiAgentOrchestrator` run's candidate is registered into
the new `ApprovalEngine`. `ApprovalCandidate.status` staying eternally
`"pending_review"` was a deliberate Phase 5 design (see that file's
docstring: "no execution path... explicitly out of scope") — Phase 6's
`ApprovalRecord.state` is the new, genuinely mutable status field
`ApprovalCandidate` never had.

## Determination: which existing roles can safely approve

**`md` alone.** No role invention was needed or made. Reasoning:
1. `md` is already the only role with authority that spans desks/business
   areas rather than being scoped to one (user management, login history,
   Phase 5's multi-agent workflow).
2. Every desk role (`desk1`-`desk4`) is explicitly scoped to one business
   area in every place role gating exists in this codebase (Sales→desk1,
   Tender→desk2, Accounts→desk3, Stock→desk4) and has never been granted
   authority outside it.
3. An `ApprovalCandidate`'s `supporting_agents` frequently spans more than
   one business area (e.g. `outstanding_agent` + `financial_agent` for an
   `OUTSTANDING_RISK` workflow) — no single desk role has visibility or
   authority over that combined scope; only `md` does.
4. Extending approval authority to a desk role would be inventing a
   permission this application has never had, which Part 4 explicitly
   forbids ("Do NOT create a hidden admin bypass" / "Determine actual
   authorized roles from the existing application").

`agent_core/approval/approval_rules.py::APPROVER_ROLES = frozenset({"md"})`
is the single source of truth for this — `can_approve(role)` is the only
function anything in the Approval Engine or its API ever calls to decide
who may review/approve/reject/execute.
