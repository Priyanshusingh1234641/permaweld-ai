import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk2"));

router.get("/years", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:years", 5 * 60 * 1000, () => pyClient.get("/tender/years"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const yearQuery = z.object({ year: z.string().optional() });

router.get("/overview", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`tender:overview:${year ?? "all"}`, 5 * 60 * 1000, () =>
      pyClient.get("/tender/overview", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/data", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`tender:data:${year ?? "all"}`, 5 * 60 * 1000, () =>
      pyClient.get("/tender/data", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/meta", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/meta"));
  } catch (err) {
    next(err);
  }
});

router.get("/saved", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:saved", 30 * 1000, () => pyClient.get("/tender/saved"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.post("/saved", async (req, res, next) => {
  try {
    const data = await pyClient.post("/tender/saved", req.body);
    invalidate("tender:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.delete("/saved/:offerNo", async (req, res, next) => {
  try {
    const data = await pyClient.delete(`/tender/saved/${encodeURIComponent(req.params.offerNo)}`);
    invalidate("tender:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/awarded", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:awarded", 30 * 1000, () => pyClient.get("/tender/awarded"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.post("/awarded", async (req, res, next) => {
  try {
    const data = await pyClient.post("/tender/awarded", req.body);
    invalidate("tender:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
