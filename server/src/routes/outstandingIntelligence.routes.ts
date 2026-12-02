/**
 * Outstanding Intelligence API — Smart Features Phase 3.
 * READ-ONLY proxy to fastapi_service/routers/outstanding_intelligence.py.
 *
 * /current: requireRole("md", "desk3") — mirrors ACCOUNTS_ROLES
 * (next-app/lib/domain/roles.ts), the existing Outstanding page's own gate,
 * and OutstandingAgent's own registered permission
 * (agent_core/integrations/registration.py). No new permission invented.
 *
 * /comparison: requireRole("md") only — mirrors Phase 2's existing
 * daily-snapshot comparison endpoint exactly; this module does not blend
 * that boundary with /current's broader one.
 */
import { NextFunction, Request, Response, Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

router.get("/current", requireRole("md", "desk3"), async (req, res, next) => {
  try {
    const data = await pyClient.get("/outstanding-intelligence/current", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/comparison", requireRole("md"), async (req, res, next) => {
  try {
    const data = await pyClient.get("/outstanding-intelligence/comparison", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// /payables: same requireRole("md", "desk3") gate as /current — MD-priority
// reconciliation pass (2026-12-02), see fastapi_service/routers/
// outstanding_intelligence.py's own docstring for what this covers.
router.get("/payables", requireRole("md", "desk3"), async (req, res, next) => {
  try {
    const data = await pyClient.get("/outstanding-intelligence/payables", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
