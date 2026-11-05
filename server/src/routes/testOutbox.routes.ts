/**
 * TEST MODE outbox viewer API — MASTER TASK v3, Parts 4/6/8.
 * READ-ONLY proxy to fastapi_service/routers/test_outbox.py.
 *
 * requireRole("md") — every queued record may contain real business
 * figures (stock alerts, the daily business report, collections/tender
 * drafts), so this is gated the same as those sources themselves.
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

router.get("/list", async (req, res, next) => {
  try {
    const params: Record<string, unknown> = { role: req.user!.role };
    if (req.query.channel) params.channel = req.query.channel;
    if (req.query.limit) params.limit = req.query.limit;
    const data = await pyClient.get("/test-outbox/list", params);
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
