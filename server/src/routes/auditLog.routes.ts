import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

// MASTER TASK v4, Phase 7 — the hash-chained, append-only audit log
// viewer. md-only — a compliance/trust surface, not a general activity
// feed.
const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/entries", async (req, res, next) => {
  try {
    res.json(
      await pyClient.get("/audit-log/entries", {
        role: req.user!.role,
        limit: req.query.limit,
        offset: req.query.offset,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/verify", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/audit-log/verify", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

export default router;
