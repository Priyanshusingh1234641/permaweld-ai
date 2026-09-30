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

router.get("/ai-summary", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/forecasting/ai-summary"));
  } catch (err) {
    next(err);
  }
});

export default router;
