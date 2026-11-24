/**
 * Human Approval Engine + Safe Action Framework — Phase 6.
 * Proxies straight to fastapi_service/routers/agent_core_approvals.py.
 *
 * Every route is gated to `md` only — per APPROVAL_ARCHITECTURE_AUDIT.md,
 * `md` is the sole role in this application with cross-desk administrative
 * authority (it already manages users and login history, and was already
 * the sole role permitted to run a Phase 5 multi-agent workflow). Desk
 * roles were never granted approval authority anywhere in this codebase,
 * so none is invented here. `role` and `username` (from the authenticated
 * JWT, never from the request body) are forwarded to FastAPI, which
 * re-checks permission server-side — the same defense-in-depth pattern
 * agentCoreTest.routes.ts already uses.
 *
 * FastAPI's own status codes (400 invalid transition, 403 unauthorized
 * approver, 404 unknown approval_id) are forwarded as-is via
 * `forwardFastApiError`, rather than collapsing to the generic error
 * handler's 500 — the same pattern quotation.routes.ts already established
 * for propagating a real upstream status code through pyClient's axios
 * error.
 */
import { NextFunction, Request, Response, Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

const listSchema = z.object({
  state: z.string().optional(),
});

router.get("/", validate(listSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/approvals/list", {
      state: req.query.state,
      role: req.user!.role,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// MASTER TASK v4, Phase 7 — unified pending-actions list. Registered
// BEFORE GET "/:id" below, deliberately — Express matches routes in
// registration order, and "/:id" would otherwise swallow a request to
// "/unified" (treating "unified" as the :id param) before this route
// is ever reached.
router.get("/unified", async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/approvals/unified/list", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/:id", async (req, res, next) => {
  try {
    const data = await pyClient.post(`/agent-core/approvals/${encodeURIComponent(req.params.id)}/get`, {
      role: req.user!.role,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const decisionSchema = z.object({
  note: z.string().optional(),
});

// Multi-person accounts — `person_name` (the token's own `name` claim,
// never the request body) rides alongside role/username on the three
// routes that actually set ApprovalRecord.reviewer/reviewer_name
// (review/approve/reject). /execute doesn't track a reviewer identity at
// all today (only `role`, via SafeActionExecutor — see its own module),
// so there's nothing to extend there without inventing a new field with
// no consumer; /unified/.../reject fans out across several OTHER draft
// stores (WhatsApp/tender/challan/payment-chaser/RFQ), each with its own
// unrelated `decided_by` convention — left untouched, same scope boundary.

router.post("/:id/review", validate(decisionSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(`/agent-core/approvals/${encodeURIComponent(req.params.id)}/review`, {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
      person_name: req.user!.name,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/:id/approve", validate(decisionSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(`/agent-core/approvals/${encodeURIComponent(req.params.id)}/approve`, {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
      person_name: req.user!.name,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/:id/reject", validate(decisionSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(`/agent-core/approvals/${encodeURIComponent(req.params.id)}/reject`, {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
      person_name: req.user!.name,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const executeSchema = z.object({
  action_type: z.string(),
  idempotency_key: z.string().optional(),
});

router.post("/:id/execute", validate(executeSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(`/agent-core/approvals/${encodeURIComponent(req.params.id)}/execute`, {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const unifiedRejectSchema = z.object({
  reason: z.string().optional(),
});

router.post("/unified/:sourceType/:itemId/reject", validate(unifiedRejectSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(
      `/agent-core/approvals/unified/${encodeURIComponent(req.params.sourceType)}/${encodeURIComponent(req.params.itemId)}/reject`,
      { ...req.body, role: req.user!.role, username: req.user!.username }
    );
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
