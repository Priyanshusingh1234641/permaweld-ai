import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/years", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("overview:years", 5 * 60 * 1000, () => pyClient.get("/overview/years"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const overviewQuery = z.object({ year: z.string().min(1) });

router.get("/", validate(overviewQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof overviewQuery>;
    const { value, hit } = await getOrSet(`overview:${year}`, 5 * 60 * 1000, () =>
      pyClient.get("/overview", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

export default router;
