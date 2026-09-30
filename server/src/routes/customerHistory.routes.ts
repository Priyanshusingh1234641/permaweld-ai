import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

// Phase 28 — Canonical Customer History. Same md-only gate as
// client.routes.ts (the existing Customer Lookup) — no new role, no
// bypass. Thin proxy only; all real logic lives in FastAPI's
// agent_core/customer_history/.

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/:name/profile", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/customer-history/${encodeURIComponent(req.params.name)}/profile`));
  } catch (err) {
    next(err);
  }
});

router.get("/:name/timeline", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/customer-history/${encodeURIComponent(req.params.name)}/timeline`));
  } catch (err) {
    next(err);
  }
});

router.get("/:name/context", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/customer-history/${encodeURIComponent(req.params.name)}/context`));
  } catch (err) {
    next(err);
  }
});

export default router;
