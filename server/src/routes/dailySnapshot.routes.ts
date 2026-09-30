/**
 * Daily Snapshot & Historical Comparison API — Smart Features Phase 2.
 * READ-mostly proxy to fastapi_service/routers/daily_snapshot.py.
 *
 * md-only, matching INTELLIGENCE_ROLES (next-app/lib/domain/roles.ts) — the
 * same gate Daily Intelligence/Forecasting/Predictions/Analytics already
 * use. `role` comes from the authenticated JWT, never the request body, and
 * is forwarded to FastAPI for its own defense-in-depth re-check — the same
 * pattern agentCoreTest.routes.ts already uses.
 *
 * /capture is the only write-shaped route here, and even it only appends/
 * updates a row in agent_core's own isolated daily_snapshots.json file — it
 * never sends a message, modifies a business record, or executes a payment.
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

const captureSchema = z.object({
  snapshot_date: z.string().optional(),
  triggered_by: z.string().optional(),
});

router.post("/capture", validate(captureSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/daily-snapshot/capture", {
      ...req.body,
      role: req.user!.role,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/list", async (req, res, next) => {
  try {
    const data = await pyClient.get("/daily-snapshot/list", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/comparison", async (req, res, next) => {
  try {
    const data = await pyClient.get("/daily-snapshot/comparison", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
