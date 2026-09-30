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

router.post("/run/:job", requireMd, async (req, res) => {
  const ok = await runJobNow(req.params.job);
  if (!ok) return res.status(400).json({ error: "Unknown job" });
  res.json({ status: "ok" });
});

export default router;
