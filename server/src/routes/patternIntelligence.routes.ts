import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

// Phase 32 — Business & Customer Pattern Intelligence. Same md-only gate as
// customerIdentity.routes.ts / tallyConnect.routes.ts / outstandingIntelligence.routes.ts
// — no new role, no bypass. Thin proxy only; all real logic + a second,
// internal role check (defense in depth) live in FastAPI's
// agent_core/pattern_intelligence/.

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/pattern-intelligence"));
  } catch (err) {
    next(err);
  }
});

router.get("/customer/:canonicalCustomerId", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/pattern-intelligence/customer/${encodeURIComponent(req.params.canonicalCustomerId)}`));
  } catch (err) {
    next(err);
  }
});

export default router;
