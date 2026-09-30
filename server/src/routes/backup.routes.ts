import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireMd, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part
// 4 — consolidated from 4 identical duplicate copies). Its use below
// alongside the router-wide requireRole("md") above is a pre-existing
// redundancy (every route here is already md-only before reaching
// requireMd) — left as-is, out of this consolidation's scope.

router.get("/stats", requireMd, async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/backup/stats"));
  } catch (err) {
    next(err);
  }
});

router.get("/list", requireMd, async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/backup/list"));
  } catch (err) {
    next(err);
  }
});

router.post("/run", requireMd, async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/backup/run?backup_type=${req.query.backup_type ?? "manual"}`));
  } catch (err) {
    next(err);
  }
});

const restoreSchema = z.object({ zip_path: z.string().min(1) });

router.post("/restore", requireMd, validate(restoreSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/backup/restore", req.body));
  } catch (err) {
    next(err);
  }
});

export default router;
