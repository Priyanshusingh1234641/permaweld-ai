import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk1"));

router.get("/years", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("sales:years", 5 * 60 * 1000, () => pyClient.get("/sales/years"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const yearQuery = z.object({ year: z.string().min(1) });

router.get("/overview", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`sales:overview:${year}`, 5 * 60 * 1000, () =>
      pyClient.get("/sales/overview", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/clients", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`sales:clients:${year}`, 5 * 60 * 1000, () =>
      pyClient.get("/sales/clients", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/monthly", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`sales:monthly:${year}`, 5 * 60 * 1000, () =>
      pyClient.get("/sales/monthly", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

export default router;
