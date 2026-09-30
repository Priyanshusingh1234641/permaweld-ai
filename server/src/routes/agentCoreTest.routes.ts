/**
 * Manual test API for the new agent_core agents (Phase 2: FinancialAgent,
 * BusinessMonitoringAgent; Phase 3: InventoryAgent, OutstandingAgent;
 * Phase 4: SalesIntelligenceAgent, ForecastingAgent).
 * READ ONLY — proxies straight to fastapi_service/routers/agent_core_test.py,
 * which never writes to any business data file.
 *
 * Role gating mirrors agent_core/integrations/registration.py's own
 * allowed_roles for each agent (financial_agent -> md/desk3,
 * business_monitoring_agent -> md, inventory_agent -> md/desk4,
 * outstanding_agent -> md/desk3, sales_intelligence_agent -> md/desk1,
 * forecasting_agent -> md), so a caller can't reach any endpoint without
 * the right role — matching every other route file's requireRole()
 * pattern in this codebase. The role is also forwarded to FastAPI (as
 * `role` in the body) so the agent registry can re-check permission
 * server-side too, the same defense-in-depth pattern alerts.routes.ts
 * already uses for its role-scoped notification endpoints.
 *
 * Phase 7 bug fix: every route below now forwards FastAPI's real status
 * code (403 from the registry's own defense-in-depth role re-check, 429
 * from Part 8's new rate limiting, etc.) via forwardFastApiError, the same
 * helper agentCoreApprovals.routes.ts already established — found live,
 * during Phase 7's own end-to-end rate-limit testing: `next(err)` handed
 * the raw axios error straight to the generic errorHandler, which always
 * responds 500 regardless of the upstream status. This was a real, latent
 * bug in every route in this file since Phase 5 (masked because no prior
 * phase's testing ever exercised a FastAPI 4xx specifically through one of
 * these proxy routes — Phase 5/6's own security tests for /events/test and
 * /workflow/test only ever produced 401/403 at the Express layer itself,
 * never a FastAPI-originated 4xx reaching this catch block).
 */
import { NextFunction, Request, Response, Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

const financialSchema = z.object({
  capabilities: z.array(z.string()).optional(),
  year: z.string().optional(),
});

router.post(
  "/financial",
  requireRole("md", "desk3"),
  validate(financialSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/test/financial", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

const monitoringSchema = z.object({
  signals: z.array(z.string()).optional(),
});

router.post(
  "/business-monitoring",
  requireRole("md"),
  validate(monitoringSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/test/business-monitoring", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

const inventorySchema = z.object({
  modes: z.array(z.string()).optional(),
});

router.post(
  "/inventory",
  requireRole("md", "desk4"),
  validate(inventorySchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/test/inventory", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

const outstandingSchema = z.object({
  capabilities: z.array(z.string()).optional(),
});

router.post(
  "/outstanding",
  requireRole("md", "desk3"),
  validate(outstandingSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/test/outstanding", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

const salesSchema = z.object({
  capabilities: z.array(z.string()).optional(),
});

router.post(
  "/sales",
  requireRole("md", "desk1"),
  validate(salesSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/test/sales", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

const forecastingSchema = z.object({
  capabilities: z.array(z.string()).optional(),
});

router.post(
  "/forecasting",
  requireRole("md"),
  validate(forecastingSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/test/forecasting", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

// ======================================================================
// Smart Features Phase 1 — Daily Business Intelligence summary. md-only,
// matching INTELLIGENCE_ROLES (next-app/lib/domain/roles.ts) — the same
// gate every other Daily Intelligence/Forecasting/Predictions/Analytics
// page already uses. Proxies straight to fastapi_service's new
// /agent-core-test/daily-summary, which only composes 4 already-registered
// read-only agents — no new business calculation.
// ======================================================================

router.post("/daily-summary", requireRole("md"), async (req, res, next) => {
  try {
    const data = await pyClient.post("/agent-core-test/daily-summary", {
      role: req.user!.role,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// ======================================================================
// Phase 5 — event / multi-agent workflow test endpoints (Part 11).
// md-only: these coordinate every agent in the registry, a broader surface
// than any single-agent endpoint above. READ ONLY — proxies straight to
// fastapi_service/routers/agent_core_test.py's /events/test and
// /workflow/test, which never dispatch a write action.
// ======================================================================

const eventTestSchema = z.object({
  domain_event_type: z.string(),
  trigger_type: z.string().optional(),
  source: z.string().optional(),
  payload: z.record(z.any()).optional(),
});

router.post(
  "/events/test",
  requireRole("md"),
  validate(eventTestSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/events/test", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

const workflowTestSchema = z.object({
  domain_event_type: z.string().optional(),
  trigger_type: z.string().optional(),
  source: z.string().optional(),
  payload: z.record(z.any()).optional(),
  agents: z.array(z.string()).optional(),
});

router.post(
  "/workflow/test",
  requireRole("md"),
  validate(workflowTestSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core-test/workflow/test", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

// ======================================================================
// Phase 7 — reliability test harness (retry / circuit breaker
// demonstration). md-only, same rationale as every endpoint above: proxies
// straight to fastapi_service/routers/agent_core_operations.py's
// synthetic, never-registered-in-production test agent — no business data
// is touched.
// ======================================================================

const simulateTransientFailureSchema = z.object({
  fail_times: z.number().optional(),
  agent_id: z.string().optional(),
});

router.post(
  "/operations/test/simulate-transient-failure",
  requireRole("md"),
  validate(simulateTransientFailureSchema),
  async (req, res, next) => {
    try {
      const data = await pyClient.post("/agent-core/operations/test/simulate-transient-failure", {
        ...req.body,
        role: req.user!.role,
      });
      res.json(data);
    } catch (err) {
      forwardFastApiError(err, res, next);
    }
  }
);

export default router;
