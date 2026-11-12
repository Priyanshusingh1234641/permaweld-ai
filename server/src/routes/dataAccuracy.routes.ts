/**
 * Data Accuracy API — MASTER TASK v3, Part 2.
 * READ-ONLY proxy to fastapi_service/routers/data_accuracy.py.
 *
 * requireRole("md") — data accuracy across sales/outstanding/stock is an
 * MD-level concern, mirroring the "sales" and "automation" alert
 * categories' own md-only gate (agent_core/alerts/alert_categories.py).
 */
import { NextFunction, Request, Response, Router } from "express";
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

router.get("/report", async (req, res, next) => {
  try {
    const data = await pyClient.get("/data-accuracy/report", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Rebuild involves a full re-read of the Tally historical store plus
// several Excel sources — can take a few seconds, longer than the shared
// 60s default is sized for on a slow day, same reasoning as tallyConnect.
// routes.ts's own INGEST_HISTORICAL_TIMEOUT_MS. Fix 2 (F2, 2026-11-12) —
// FastAPI's /rebuild now also runs the (separately slow, Tally-dependent)
// Data Accuracy report refresh immediately after the store rebuild
// itself, so this budget needs headroom for both, not just the rebuild.
const REBUILD_TIMEOUT_MS = 90_000;

router.post("/rebuild", async (req, res, next) => {
  try {
    // FastAPI's rebuild(role: str) reads role as a query param (same
    // convention as every GET endpoint here) — passed on the URL, not in
    // the POST body, since there is no request body for this endpoint.
    const data = await pyClient.post(
      `/data-accuracy/rebuild?role=${encodeURIComponent(req.user!.role)}`,
      {},
      REBUILD_TIMEOUT_MS
    );
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
