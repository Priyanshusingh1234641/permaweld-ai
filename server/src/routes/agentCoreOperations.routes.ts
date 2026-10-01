/**
 * Production Reliability / Automation Operations API — Phase 7.
 * Proxies straight to fastapi_service/routers/agent_core_operations.py.
 *
 * Every route is gated to `md` only — the same role Phase 6 already
 * established (APPROVAL_ARCHITECTURE_AUDIT.md) as the one role in this
 * application with cross-desk administrative authority, i.e. "genuine
 * operational authority" for Part 11's kill-switch requirement. No new role
 * is invented. `role` and `username` come from the authenticated JWT, never
 * from the request body, and are forwarded to FastAPI, which re-checks
 * permission server-side — the same defense-in-depth pattern
 * agentCoreApprovals.routes.ts already uses.
 *
 * FastAPI's own status codes (403 unauthorized, 429 rate-limited) are
 * forwarded as-is via forwardFastApiError, matching every other
 * agentCore*.routes.ts file.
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

router.get("/health", async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/health", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/automation-status", async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/automation-status", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// Phase 64 — per-automation enable/disable, browser-facing side. The
// schedulers themselves (server/src/services/*Scheduler.ts) read the same
// FastAPI-backed store directly via automationConfigClient.ts, not
// through this route — this exists only so the Automation Center page can
// show and change the current state.
router.get("/automation-config", async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/automation-config", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const automationConfigSetSchema = z.object({
  job_key: z.string().min(1),
  enabled: z.boolean(),
});

router.post("/automation-config/set", validate(automationConfigSetSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/automation-config/set", {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/kill-switch", async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/kill-switch", { role: req.user!.role });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const killSwitchChangeSchema = z.object({
  reason: z.string().optional(),
});

router.post("/kill-switch/activate", validate(killSwitchChangeSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/kill-switch/activate", {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/kill-switch/deactivate", validate(killSwitchChangeSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core/operations/kill-switch/deactivate", {
      ...req.body,
      role: req.user!.role,
      username: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
