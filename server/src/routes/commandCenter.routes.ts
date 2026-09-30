import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/daily-briefing", async (req, res, next) => {
  try {
    const forceRefresh = req.query.force_refresh === "true";
    if (forceRefresh) invalidate("command-center:briefing");
    const { value, hit } = await getOrSet("command-center:briefing", 30 * 60 * 1000, () =>
      pyClient.get("/command-center/daily-briefing", { force_refresh: forceRefresh })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/last-report", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/command-center/last-report"));
  } catch (err) {
    next(err);
  }
});

router.get("/dollar", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("command-center:dollar", 30 * 60 * 1000, () => pyClient.get("/command-center/dollar"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const querySchema = z.object({ query: z.string().min(1), agent: z.string().optional() });

router.post("/query", validate(querySchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/command-center/query", req.body));
  } catch (err) {
    next(err);
  }
});

export default router;
