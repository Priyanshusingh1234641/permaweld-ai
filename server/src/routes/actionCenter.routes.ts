import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 38 — Management Action Center. Same md-only gate as
// businessIntelligence.routes.ts / customerIdentity.routes.ts — no new
// role, no bypass. Thin proxy only; role/username always come from the
// verified JWT (req.user), never trusted from the request body — the same
// rule agentCoreApprovals-equivalent routes already follow.

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/action-center", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

const noteSchema = z.object({ note: z.string().max(1000).optional() });

router.post("/:actionId/approve", validate(noteSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/action-center/${encodeURIComponent(req.params.actionId)}/approve`, {
        role: req.user!.role,
        username: req.user!.username,
        note: req.body.note,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.post("/:actionId/reject", validate(noteSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/action-center/${encodeURIComponent(req.params.actionId)}/reject`, {
        role: req.user!.role,
        username: req.user!.username,
        note: req.body.note,
      })
    );
  } catch (err) {
    next(err);
  }
});

const executeSchema = z.object({ idempotency_key: z.string().max(200).optional() });

router.post("/:actionId/execute", validate(executeSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/action-center/${encodeURIComponent(req.params.actionId)}/execute`, {
        role: req.user!.role,
        username: req.user!.username,
        idempotency_key: req.body.idempotency_key,
      })
    );
  } catch (err) {
    next(err);
  }
});

export default router;
