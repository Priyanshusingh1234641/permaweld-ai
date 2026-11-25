/**
 * Purchase History API — Phase 77.
 * READ-ONLY proxy to fastapi_service/routers/purchase_history.py.
 *
 * md-only — mirrors get_purchase_history's own tool role gate
 * (agent_core/llm/tools.py TOOL_ROLE_REQUIREMENTS) and
 * next-app/lib/domain/roles.ts's INTELLIGENCE_ROLES, which the new
 * /purchase-history page is gated with. No new permission invented —
 * there is no dedicated desk for Tally-sourced supplier/AP purchase
 * data, same reasoning the tool's own role gate documents.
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

const byPartyQuery = z.object({ party: z.string().optional(), canonical_customer_id: z.string().optional() });

router.get("/by-party", validate(byPartyQuery, "query"), async (req, res, next) => {
  try {
    const data = await pyClient.get("/purchase-history/by-party", { ...req.query, role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
