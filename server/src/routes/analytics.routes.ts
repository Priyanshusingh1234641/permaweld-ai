import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

const yearComparisonQuery = z.object({ year1: z.string().min(1), year2: z.string().min(1) });

router.get("/year-comparison", validate(yearComparisonQuery, "query"), async (req, res, next) => {
  try {
    const { year1, year2 } = req.query as unknown as z.infer<typeof yearComparisonQuery>;
    const { value, hit } = await getOrSet(`analytics:year-comparison:${year1}:${year2}`, 10 * 60 * 1000, () =>
      pyClient.get("/analytics/year-comparison", { year1, year2 })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const yearQuery = z.object({ year: z.string().min(1) });

router.get("/growth", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`analytics:growth:${year}`, 10 * 60 * 1000, () =>
      pyClient.get("/analytics/growth", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/seasonal", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`analytics:seasonal:${year}`, 10 * 60 * 1000, () =>
      pyClient.get("/analytics/seasonal", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

export default router;
