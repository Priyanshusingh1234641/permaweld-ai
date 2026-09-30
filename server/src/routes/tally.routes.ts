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
router.get("/overview", cachedGet("tally:overview", "/tally/overview"));
router.get("/sales", cachedGet("tally:sales", "/tally/sales"));
router.get("/stock", cachedGet("tally:stock", "/tally/stock"));
router.get("/outstanding", cachedGet("tally:outstanding", "/tally/outstanding"));
router.get("/purchases", cachedGet("tally:purchases", "/tally/purchases"));
router.get("/quick-questions", cachedGet("tally:quick-questions", "/tally/quick-questions"));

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
