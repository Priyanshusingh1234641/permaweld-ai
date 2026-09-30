/**
 * Continuous Learning Foundation API — Phase 23.
 * Proxies straight to fastapi_service/routers/learning.py.
 *
 * md-only throughout (requireRole("md")) — matches INTELLIGENCE_ROLES,
 * the same gate the Recommendation Feed itself already uses. Not a new
 * permission. `role`/`username` come from the verified JWT, never the
 * request body — the same defense-in-depth pattern agentCoreApprovals.
 * routes.ts already uses.
 */
import { NextFunction, Response, Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";
import { getLearningCaptureStatus, getSnapshotSchedulerStatus } from "../services/snapshotScheduler";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

// Same pattern agentCoreApprovals.routes.ts/alertAcknowledgements.routes.ts
// already use: forward FastAPI's real status code (e.g. a 404 for an
// unknown evidence_id, a 400 for an invalid decision) instead of letting
// the generic error handler collapse everything to a 500.
function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

router.post("/evidence/capture-recommendations", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/evidence/capture-recommendations", {
      role: req.user!.role,
      triggered_by: "manual",
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/evidence", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/evidence/list", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const feedbackSchema = z.object({
  decision: z.enum(["ACCEPTED", "REJECTED"]),
});

// Phase 36A, Part 5 — explanation is now REQUIRED: a real outcome must
// carry real provenance, never a blank one-click submission.
const outcomeSchema = z.object({
  outcome: z.enum(["SUCCESS", "FAILURE", "INCONCLUSIVE"]),
  explanation: z.string().trim().min(1, "A short explanation is required to record a real outcome.").max(1000),
  confirm_correction: z.boolean().optional(),
});

router.post("/recommendations/:evidenceId/view", async (req, res, next) => {
  try {
    const data = await pyClient.post(`/learning/recommendations/${req.params.evidenceId}/view`, {
      role: req.user!.role,
      username: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/recommendations/:evidenceId/feedback", validate(feedbackSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(`/learning/recommendations/${req.params.evidenceId}/feedback`, {
      role: req.user!.role,
      username: req.user!.username,
      decision: req.body.decision,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/recommendations/:evidenceId/outcome", validate(outcomeSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post(`/learning/recommendations/${req.params.evidenceId}/outcome`, {
      role: req.user!.role,
      username: req.user!.username,
      outcome: req.body.outcome,
      explanation: req.body.explanation,
      confirm_correction: req.body.confirm_correction ?? false,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 35 — structured training-readiness report / training-candidate
// export. Both read-only; never mutates the evidence store or the Model
// Registry.
router.get("/dataset-readiness", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/dataset-readiness", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/training-candidates", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/training-candidates", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 34 — real automatic outcome observation sweep. Never claims
// SUCCESS/FAILURE, only ever the neutral OBSERVED status — see
// agent_core.learning.automatic_observation. Manually triggered, same
// pattern as /evidence/capture-recommendations above.
router.post("/observations/sweep", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/observations/sweep", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/dataset", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/dataset", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/readiness", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/readiness", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/validate", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/validate", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/operations", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/operations", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 30 — read-only point-in-time observation leakage validation +
// granular training-readiness status. Same md-only gate as every other
// route in this router.
router.get("/point-in-time-status", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/point-in-time-status", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 31 — read-only training eligibility gate + model registry view.
router.get("/training-eligibility", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/training-eligibility", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/model-registry", async (req, res, next) => {
  try {
    const data = await pyClient.post("/learning/model-registry", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 26, Part 7 — Express-process-local data (the scheduler's own
// in-memory status), so no FastAPI round-trip is needed. Mirrors the
// existing scheduler.routes.ts `GET /status` pattern.
router.get("/collection-health", (req, res) => {
  res.json({
    snapshotScheduler: getSnapshotSchedulerStatus(),
    learningCapture: getLearningCaptureStatus(),
  });
});

export default router;
