import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

// Phase 55 — Continuous Business Data Ingestion & Freshness. md-only at
// this router level, matching live-sync.routes.ts's exact convention (this
// exposes source file paths/record counts — internal operational detail,
// Section 11 — not raw business figures, but still not for general roles).
const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

// A short cache (not the 60s live-sync uses) — a hash-based status check
// is cheap (a handful of file reads) but there is no reason to recompute
// it on every rapid poll from an open Command Center tab.
router.get("/status", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("data-ingestion:status", 15 * 1000, () => pyClient.get("/data-ingestion/status"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const refreshSchema = z.object({
  source_id: z.string().optional(),
});

// The ONLY way a refresh is triggered from the frontend — role/username
// always come from the verified JWT, never the request body (same
// convention every other authenticated write in this codebase uses).
router.post("/refresh", validate(refreshSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-ingestion/refresh", {
      role: req.user!.role,
      username: req.user!.username,
      source_id: req.body.source_id,
    });
    invalidate("data-ingestion:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
