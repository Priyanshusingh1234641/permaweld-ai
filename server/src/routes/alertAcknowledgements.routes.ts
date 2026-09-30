/**
 * Alert Acknowledgement API — Smart Features Phase 8 Part 3.
 * Proxies straight to fastapi_service/routers/alert_acknowledgements.py.
 *
 * requireAuth only (not requireRole("md")) — unlike agentCoreApprovals,
 * authorization here varies PER ALERT CATEGORY, not by a single role for
 * the whole router (Part 3: "Other roles may acknowledge ONLY alerts they
 * are already authorized to see"). FastAPI re-checks per-category
 * authorization server-side via ALERT_CATEGORY_ROLES — the same
 * defense-in-depth pattern agentCoreApprovals.routes.ts already uses.
 * `role` and `username` come from the verified JWT, never the request
 * body.
 *
 * This is explicitly NOT the Approval Engine — acknowledging an alert is
 * not business execution and never creates an ApprovalCandidate.
 */
import { NextFunction, Request, Response, Router } from "express";
import { z } from "zod";
import { requireAuth } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

const acknowledgeSchema = z.object({
  alert_id: z.string().min(1),
  category: z.string().min(1),
  explanation: z.string(),
});

router.post("/acknowledge", validate(acknowledgeSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/alert-acknowledgements/acknowledge", {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/list", async (req, res, next) => {
  try {
    const data = await pyClient.post("/alert-acknowledgements/list", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
