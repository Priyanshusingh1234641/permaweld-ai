import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring.
// md/desk3 — the exact same real RBAC gate (ACCOUNTS_ROLES) the existing
// Outstanding page already uses (never broadened). role/username always
// come from the verified JWT, never trusted from the request body.
const router = Router();
router.use(requireAuth);
router.use(requireRole("md", "desk3"));

router.get("/dashboard", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/collection-intelligence/dashboard", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/receipts/:clientName", async (req, res, next) => {
  try {
    res.json(
      await pyClient.get(`/collection-intelligence/receipts/${encodeURIComponent(req.params.clientName)}`, {
        role: req.user!.role,
      })
    );
  } catch (err) {
    next(err);
  }
});

const createTaskSchema = z.object({
  customer_name: z.string().trim().min(1),
  customer_key: z.string().optional(),
  assigned_to: z.string().trim().min(1),
  due_date: z.string().min(1),
  priority: z.enum(["LOW", "MEDIUM", "HIGH"]).default("MEDIUM"),
  reason: z.string().max(2000).optional().default(""),
  notes: z.string().max(2000).optional().default(""),
  related_reference: z.string().max(200).optional(),
  related_amount: z.number().optional(),
});

router.post("/tasks", validate(createTaskSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/collection-intelligence/tasks", { ...req.body, role: req.user!.role, username: req.user!.username }));
  } catch (err) {
    next(err);
  }
});

router.get("/tasks", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/collection-intelligence/tasks", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

const updateTaskSchema = z.object({
  status: z.enum(["PENDING", "COMPLETED", "POSTPONED", "CANCELLED"]).optional(),
  notes: z.string().max(2000).optional(),
  append_note: z.string().max(2000).optional(),
  next_follow_up_date: z.string().optional(),
  assigned_to: z.string().optional(),
  due_date: z.string().optional(),
  priority: z.enum(["LOW", "MEDIUM", "HIGH"]).optional(),
});

router.post("/tasks/:taskId", validate(updateTaskSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/collection-intelligence/tasks/${encodeURIComponent(req.params.taskId)}`, {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/config", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/collection-intelligence/config", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

const updateConfigSchema = z.object({
  auto_task_creation_enabled: z.boolean().optional(),
  auto_task_min_risk: z.enum(["LOW", "MEDIUM", "HIGH", "CRITICAL"]).optional(),
  default_task_due_in_days: z.number().int().positive().optional(),
});

router.post("/config", requireRole("md"), validate(updateConfigSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/collection-intelligence/config", { ...req.body, role: req.user!.role, username: req.user!.username }));
  } catch (err) {
    next(err);
  }
});

// Manual trigger — same sweep the scheduler calls, md-only (desk3 can view
// the dashboard/tasks but not force a sweep).
router.post("/sweep", requireRole("md"), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/collection-intelligence/sweep", { role: "md", username: req.user!.username, triggered_by: "manual" }));
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v3, Part 8 — Collections Agent, draft mode only. GET is
// read-only; POST only ever queues to the local TEST MODE outbox (see
// fastapi_service/services/collection_intelligence_service.py's own
// docstrings) — neither path can ever reach a real sender.
router.get("/draft-followups", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/collection-intelligence/draft-followups", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.post("/queue-followup-drafts", async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/collection-intelligence/queue-followup-drafts?role=${encodeURIComponent(req.user!.role)}`, {}));
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v4, Phase 2 — Payment Chaser. Generate/view stay at
// md/desk3 (the router-level requireRole above already enforces this);
// approve/reject and dispute-flag changes are md-only. role/username
// always come from the verified JWT, never trusted from the request
// body even if the client supplies one.
const requireMdOnly = requireRole("md");

router.post("/payment-chaser/generate", async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/collection-intelligence/payment-chaser/generate", {
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/payment-chaser/drafts", async (req, res, next) => {
  try {
    res.json(
      await pyClient.get("/collection-intelligence/payment-chaser/drafts", {
        role: req.user!.role,
        status: req.query.status,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/payment-chaser/drafts/:draftId", async (req, res, next) => {
  try {
    res.json(
      await pyClient.get(`/collection-intelligence/payment-chaser/drafts/${encodeURIComponent(req.params.draftId)}`, {
        role: req.user!.role,
      })
    );
  } catch (err) {
    next(err);
  }
});

const approveChaserSchema = z.object({
  channel: z.enum(["email", "whatsapp"]),
  language: z.enum(["en", "hi"]),
});

router.post("/payment-chaser/drafts/:draftId/approve", requireMdOnly, validate(approveChaserSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/collection-intelligence/payment-chaser/drafts/${encodeURIComponent(req.params.draftId)}/approve`, {
        role: req.user!.role,
        username: req.user!.username,
        channel: req.body.channel,
        language: req.body.language,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.post("/payment-chaser/drafts/:draftId/reject", requireMdOnly, async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/collection-intelligence/payment-chaser/drafts/${encodeURIComponent(req.params.draftId)}/reject`, {
        role: req.user!.role,
        username: req.user!.username,
        reason: typeof req.body?.reason === "string" ? req.body.reason : undefined,
      })
    );
  } catch (err) {
    next(err);
  }
});

const disputeFlagSchema = z.object({
  client_name: z.string().trim().min(1),
  flagged: z.boolean(),
  reason: z.string().max(2000).optional().default(""),
});

router.post("/payment-chaser/dispute-flag", requireMdOnly, validate(disputeFlagSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/collection-intelligence/payment-chaser/dispute-flag", {
        role: req.user!.role,
        username: req.user!.username,
        client_name: req.body.client_name,
        flagged: req.body.flagged,
        reason: req.body.reason,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/payment-chaser/dispute-flags", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/collection-intelligence/payment-chaser/dispute-flags", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

export default router;
