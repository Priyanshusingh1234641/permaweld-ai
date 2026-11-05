/**
 * Daily Business Report digest API — MASTER TASK v3, Part 6.
 * Proxy to fastapi_service/routers/business_report_digest.py.
 *
 * requireRole("md"). /preview is read-only. /queue-test-send only ever
 * queues a TEST MODE outbox record — no real send path exists behind it.
 */
import { NextFunction, Response, Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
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

router.get("/preview", async (req, res, next) => {
  try {
    const data = await pyClient.get("/business-report-digest/preview", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/queue-test-send", async (req, res, next) => {
  try {
    const data = await pyClient.post(`/business-report-digest/queue-test-send?role=${encodeURIComponent(req.user!.role)}`, {});
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
