/**
 * Alert History API — Smart Features Phase 9 Part E.
 * Proxies straight to fastapi_service/routers/alert_lifecycle.py's `/list`
 * route only — `/observe` has no Express route at all (see
 * alertObservationScheduler.ts's own docstring): only the scheduled
 * server job may trigger an observation, never a browser request.
 *
 * requireAuth only (not requireRole) — authorization is per-category,
 * enforced server-side by agent_core.alerts.alert_lifecycle_service
 * (ALERT_CATEGORY_ROLES, the identical mapping every other alert-related
 * route already uses). `role` comes from the verified JWT, never the
 * request body.
 */
import { NextFunction, Request, Response, Router } from "express";
import { requireAuth } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

router.get("/list", async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/alert-lifecycle/list", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
