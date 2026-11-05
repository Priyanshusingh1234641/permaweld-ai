/**
 * Smart Stock Calculator API — MASTER TASK v3, Part 4.
 * Proxy to fastapi_service/routers/smart_stock.py.
 *
 * requireRole("md", "desk4") — mirrors the existing Stock Intelligence
 * role gate (agent_core/stock_intelligence/stock_intelligence_service.py::
 * ALLOWED_ROLES, server/src/routes/stockIntelligence.routes.ts).
 *
 * /check-alerts only ever queues TEST MODE notifications (agent_core.
 * notifications.test_mode_outbox) — no real email/WhatsApp/SMS send path
 * exists anywhere behind this endpoint.
 */
import { NextFunction, Response, Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md", "desk4"));

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

router.get("/report", async (req, res, next) => {
  try {
    const data = await pyClient.get("/smart-stock/report", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/check-alerts", async (req, res, next) => {
  try {
    const data = await pyClient.post(`/smart-stock/check-alerts?role=${encodeURIComponent(req.user!.role)}`, {});
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
