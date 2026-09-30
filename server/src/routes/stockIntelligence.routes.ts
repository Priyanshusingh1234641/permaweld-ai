/**
 * Smart Stock Intelligence API — Smart Features Phase 4.
 * READ-ONLY proxy to fastapi_service/routers/stock_intelligence.py.
 *
 * requireRole("md", "desk4") — mirrors STOCK_ROLES (next-app/lib/domain/roles.ts,
 * the existing Stock Overview/Stock Movement pages' own gate) and
 * InventoryAgent's own registered permission
 * (agent_core/integrations/registration.py). No new permission invented.
 */
import { NextFunction, Request, Response, Router } from "express";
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

router.get("/current", async (req, res, next) => {
  try {
    const data = await pyClient.get("/stock-intelligence/current", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/comparison", async (req, res, next) => {
  try {
    const data = await pyClient.get("/stock-intelligence/comparison", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 12, Part 4 — read-only, deterministic Dispatch Consumption Trends.
router.get("/dispatch-trends", async (req, res, next) => {
  try {
    const data = await pyClient.get("/stock-intelligence/dispatch-trends", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
