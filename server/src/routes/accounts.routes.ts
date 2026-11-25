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

// Phase 82 — the legacy POST /ask (CA Chat) route was removed here. It
// proxied to fastapi_service/routers/accounts.py's own now-removed /ask
// endpoint (smart_accounts.py::ask_ca_agent()) — its one unique
// capability (P&L/GST/Salary/Working-Capital/OD Q&A) was migrated to the
// main /api/ai/chat path in Phase 79 (get_financial_summary), and its
// last two real callers (Next.js's /ca-chat, retired Phase 81; the
// legacy Streamlit and Vite/React apps) were retired this phase. Every
// other route in this file is untouched.

export default router;
