import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

// Phase 37 — Unified Business Intelligence. Same md-only gate as
// customerIdentity.routes.ts / tallyConnect.routes.ts — no new role, no
// bypass. Thin proxy only; all real composition + a second, internal role
// check (defense in depth) live in FastAPI's
// agent_core/business_intelligence/service.py.

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/", async (req, res, next) => {
  try {
    const canonicalCustomerId = typeof req.query.canonical_customer_id === "string" ? req.query.canonical_customer_id : undefined;
    res.json(await pyClient.get("/business-intelligence", canonicalCustomerId ? { canonical_customer_id: canonicalCustomerId } : undefined));
  } catch (err) {
    next(err);
  }
});

export default router;
