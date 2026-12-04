import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

function cachedGet(cacheKey: string, path: string) {
  return async (_req: import("express").Request, res: import("express").Response, next: import("express").NextFunction) => {
    try {
      const { value, hit } = await getOrSet(cacheKey, 5 * 60 * 1000, () => pyClient.get(path));
      res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
    } catch (err) {
      next(err);
    }
  };
}

router.get("/files-status", cachedGet("tally:files-status", "/tally/files-status"));
router.get("/stock", cachedGet("tally:stock", "/tally/stock"));
router.get("/outstanding", cachedGet("tally:outstanding", "/tally/outstanding"));
router.get("/quick-questions", cachedGet("tally:quick-questions", "/tally/quick-questions"));

// Added 2026-12-04 (global period selector) — /overview, /sales, /purchases
// now accept from_date/to_date. The OLD cachedGet() helper above hardcodes
// one shared cache key and never forwards query params at all, which would
// have silently ignored a caller's period AND served one period's cached
// response to every other period's request — a real, bug-shaped gap, not
// a hypothetical one. stock/outstanding/files-status/quick-questions have
// no period of their own (current-balance snapshots) and keep the
// original unparameterized cachedGet() unchanged.
const periodQuery = z.object({
  from_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  to_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
});

function cachedPeriodGet(cacheKeyPrefix: string, path: string) {
  return async (req: import("express").Request, res: import("express").Response, next: import("express").NextFunction) => {
    try {
      const { from_date, to_date } = req.query as unknown as z.infer<typeof periodQuery>;
      const cacheKey = `${cacheKeyPrefix}:${from_date ?? ""}:${to_date ?? ""}`;
      const { value, hit } = await getOrSet(cacheKey, 5 * 60 * 1000, () => pyClient.get(path, { from_date, to_date }));
      res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
    } catch (err) {
      next(err);
    }
  };
}

router.get("/overview", validate(periodQuery, "query"), cachedPeriodGet("tally:overview", "/tally/overview"));
router.get("/sales", validate(periodQuery, "query"), cachedPeriodGet("tally:sales", "/tally/sales"));
router.get("/purchases", validate(periodQuery, "query"), cachedPeriodGet("tally:purchases", "/tally/purchases"));

const analyticsQuery = z.object({
  current_rate: z.coerce.number().optional(),
  new_rate: z.coerce.number().optional(),
});

router.get("/analytics", validate(analyticsQuery, "query"), async (req, res, next) => {
  try {
    const { current_rate, new_rate } = req.query as unknown as z.infer<typeof analyticsQuery>;
    const { value, hit } = await getOrSet(`tally:analytics:${current_rate ?? 84}:${new_rate ?? 89}`, 5 * 60 * 1000, () =>
      pyClient.get("/tally/analytics", { current_rate, new_rate })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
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
    const data = await pyClient.post("/tally/ask", req.body);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
