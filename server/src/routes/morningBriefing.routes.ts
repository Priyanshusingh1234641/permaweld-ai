/**
 * MD Morning Briefing API — MASTER TASK v3, Part 6.
 * READ-ONLY proxy to fastapi_service/routers/morning_briefing.py.
 *
 * requireRole("md") — same gate as /daily-summary and the JARVIS
 * get_daily_briefing tool this content is built from.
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

router.get("/today", async (req, res, next) => {
  try {
    const data = await pyClient.get("/morning-briefing/today", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
