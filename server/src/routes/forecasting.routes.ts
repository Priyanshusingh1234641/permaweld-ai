import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

function cachedGet(cacheKey: string, path: string) {
  return async (_req: import("express").Request, res: import("express").Response, next: import("express").NextFunction) => {
    try {
      const { value, hit } = await getOrSet(cacheKey, 10 * 60 * 1000, () => pyClient.get(path));
      res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
    } catch (err) {
      next(err);
    }
  };
}

router.get("/revenue", cachedGet("forecasting:revenue", "/forecasting/revenue"));
router.get("/demand", cachedGet("forecasting:demand", "/forecasting/demand"));
router.get("/risks", cachedGet("forecasting:risks", "/forecasting/risks"));

// RBAC audit fix (2026-11-19, Fix 5) — the real caching/regenerate logic
// lives in FastAPI (fastapi_service/routers/forecasting.py, 6h TTL), so
// this stays a thin passthrough rather than an Express-level cache too
// (every other GET in this file ALSO has its own Express `cachedGet`
// wrapper, but double-caching this one would make "regenerate" semantics
// ambiguous — which layer's cache is actually bypassed?). `regenerate`
// is the one query param this route forwards at all.
router.get("/ai-summary", async (req, res, next) => {
  try {
    const regenerate = req.query.regenerate === "true";
    res.json(await pyClient.get("/forecasting/ai-summary", regenerate ? { regenerate: true } : undefined));
  } catch (err) {
    next(err);
  }
});

export default router;
