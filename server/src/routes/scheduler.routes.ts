import { Router } from "express";
import { requireAuth, requireMd } from "../middleware/auth";
import { getSchedulerStatus, runJobNow } from "../services/scheduler";

const router = Router();
router.use(requireAuth);

// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part 4
// — consolidated from 4 identical duplicate copies).

router.get("/status", requireMd, (_req, res) => {
  res.json(getSchedulerStatus());
});

// Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md R1) —
// this handler previously had no try/catch and no `next` parameter. It
// was low-*practical*-risk today because runJobNow()'s own internals
// already catch a job's own failure (server/src/services/scheduler.ts),
// but it had zero defense-in-depth against runJobNow() itself throwing
// for any other reason, or a future change to its contract — the one
// gap this whole codebase's global unhandledRejection/uncaughtException
// handler (server/src/index.ts) exists to catch. Routed through the
// standard next(err) -> errorHandler path like every other route now.
router.post("/run/:job", requireMd, async (req, res, next) => {
  try {
    const ok = await runJobNow(req.params.job);
    if (!ok) return res.status(400).json({ error: "Unknown job" });
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

export default router;
