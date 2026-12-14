/**
 * Contribution API — the MD's brief, 2026-12-14.
 * READ-ONLY proxy to fastapi_service/routers/contribution.py.
 *
 * md-only. This is the most commercially sensitive view in the app: it
 * exposes landed COST, and therefore margin per product, per shipment and
 * per contract customer. No desk has a business reason to see what goods
 * cost us, and widening it later is a decision, not a default.
 *
 * The gate exists in THREE places on purpose, all mirroring one rule:
 *   - requireRole("md") here
 *   - _require_md() in the FastAPI router (which fails closed on an
 *     absent role, unlike the permissive defaults used elsewhere)
 *   - TOOL_ROLE_REQUIREMENTS["get_contribution"] for PermaBot
 * docs/permissions_matrix.json mirrors them and a contract test fails if
 * any of them drift apart.
 *
 * Every route is a GET. There is no write path to add to by accident.
 */
import { NextFunction, Request, Response, Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

// YYYY-MM-DD only. A free-form date string would reach a SQL-free Python
// path anyway, but a shape check here keeps a typo from becoming a
// confusing empty period instead of a clear 400.
const isoDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "expected YYYY-MM-DD");
const periodQuery = z.object({
  period_start: isoDate.optional(),
  period_end: isoDate.optional(),
});
const currencyQuery = periodQuery.extend({
  // Bounded here as well as in FastAPI's own Query(ge=-50, le=50): beyond
  // this a "what-if" stops being a sensitivity and starts reading as a
  // projection, which this feature must never produce.
  what_if_pct: z.coerce.number().min(-50).max(50).optional(),
});

function proxy(path: string) {
  return async (req: Request, res: Response, next: NextFunction) => {
    try {
      res.json(await pyClient.get(path, { ...req.query, role: req.user!.role }));
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  };
}

router.get("/periods", proxy("/contribution/periods"));
router.get("/summary", validate(periodQuery, "query"), proxy("/contribution/summary"));
router.get("/products", validate(periodQuery, "query"), proxy("/contribution/products"));
router.get("/shipments", validate(periodQuery, "query"), proxy("/contribution/shipments"));
router.get("/currency", validate(currencyQuery, "query"), proxy("/contribution/currency"));
router.get("/contracts", validate(periodQuery, "query"), proxy("/contribution/contracts"));

export default router;
