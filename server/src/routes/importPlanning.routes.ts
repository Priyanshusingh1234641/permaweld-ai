import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/velocity", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("import-planning:velocity", 10 * 60 * 1000, () => pyClient.get("/import-planning/velocity"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/stock-aging", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("import-planning:stock-aging", 10 * 60 * 1000, () => pyClient.get("/import-planning/stock-aging"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/plan", async (req, res, next) => {
  try {
    const budget = req.query.budget_inr;
    const { value, hit } = await getOrSet(`import-planning:plan:${budget ?? 2000000}`, 10 * 60 * 1000, () =>
      pyClient.get("/import-planning/plan", { budget_inr: budget })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/capital-allocation", async (req, res, next) => {
  try {
    const capital = req.query.available_capital;
    const { value, hit } = await getOrSet(`import-planning:capital:${capital ?? 1000000}`, 10 * 60 * 1000, () =>
      pyClient.get("/import-planning/capital-allocation", { available_capital: capital })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/fx-impact", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("import-planning:fx", 10 * 60 * 1000, () => pyClient.get("/import-planning/fx-impact"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/ai-import-advice", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/import-planning/ai-import-advice", { budget: req.query.budget }));
  } catch (err) {
    next(err);
  }
});

router.get("/ai-capital-advice", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/import-planning/ai-capital-advice", { capital: req.query.capital }));
  } catch (err) {
    next(err);
  }
});

export default router;
