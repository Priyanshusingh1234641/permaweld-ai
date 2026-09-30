import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/report", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("quarter-validation:report", 10 * 60 * 1000, () => pyClient.get("/quarter-validation/report"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/ai-validation", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/quarter-validation/ai-validation"));
  } catch (err) {
    next(err);
  }
});

export default router;
