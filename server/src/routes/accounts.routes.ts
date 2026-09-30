import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk3"));

const yearQuery = z.object({ year: z.string().optional() });

function cachedGet(cacheKey: string, path: string, params?: Record<string, unknown>) {
  return async (req: import("express").Request, res: import("express").Response, next: import("express").NextFunction) => {
    try {
      const { value, hit } = await getOrSet(cacheKey, 10 * 60 * 1000, () => pyClient.get(path, params));
      res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
    } catch (err) {
      next(err);
    }
  };
}

router.get("/pl", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`accounts:pl:${year ?? "all"}`, 10 * 60 * 1000, () =>
      pyClient.get("/accounts/pl", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/working-capital", cachedGet("accounts:wc", "/accounts/working-capital"));

router.get("/gst", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`accounts:gst:${year ?? "all"}`, 10 * 60 * 1000, () =>
      pyClient.get("/accounts/gst", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/salary", cachedGet("accounts:salary", "/accounts/salary"));
router.get("/outstanding", cachedGet("accounts:outstanding", "/accounts/outstanding"));
router.get("/cashflow", cachedGet("accounts:cashflow", "/accounts/cashflow"));

router.get("/od-settings", cachedGet("accounts:od-settings", "/accounts/od-settings"));

const odSettingsSchema = z.object({
  od_limit: z.number(),
  bank: z.string().optional(),
  rate: z.number().optional(),
});

router.post("/od-settings", validate(odSettingsSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/accounts/od-settings", req.body);
    invalidate("accounts:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const askBody = z.object({
  query: z.string().min(1),
  history: z.array(z.record(z.string(), z.unknown())).default([]),
});

router.post("/ask", validate(askBody), async (req, res, next) => {
  try {
    const data = await pyClient.post("/accounts/ask", req.body);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
