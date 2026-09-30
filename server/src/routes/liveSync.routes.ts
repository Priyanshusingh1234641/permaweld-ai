import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/status", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("live-sync:status", 60 * 1000, () => pyClient.get("/live-sync/status"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.post("/sync", async (_req, res, next) => {
  try {
    const data = await pyClient.post("/live-sync/sync");
    invalidate("live-sync:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/today-summary", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("live-sync:today", 60 * 1000, () => pyClient.get("/live-sync/today-summary"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

export default router;
