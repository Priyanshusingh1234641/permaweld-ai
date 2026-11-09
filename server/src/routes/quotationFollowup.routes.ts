import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 58 — Customer Follow-up & Quotation-to-Order Automation.
// md/desk1/desk2 — the exact same real RBAC gate
// server/src/routes/quotation.routes.ts already uses for the quotation
// feature this extends (never broadened). role/username always come from
// the verified JWT, never trusted from the request body.
const router = Router();
router.use(requireAuth);
router.use(requireRole("md", "desk1", "desk2"));

router.get("/dashboard", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/quotation-followup/dashboard", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/quotations/:quoteNo", async (req, res, next) => {
  try {
    res.json(
      await pyClient.get(`/quotation-followup/quotations/${encodeURIComponent(req.params.quoteNo)}`, { role: req.user!.role })
    );
  } catch (err) {
    next(err);
  }
});

const setStatusSchema = z.object({
  status: z.enum(["PENDING", "ACCEPTED", "REJECTED", "EXPIRED"]),
  notes: z.string().max(2000).optional().default(""),
});

router.post("/quotations/:quoteNo/status", validate(setStatusSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/quotation-followup/quotations/${encodeURIComponent(req.params.quoteNo)}/status`, {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

const convertSchema = z.object({
  order_reference: z.string().trim().min(1, "A real order/invoice reference is required."),
  notes: z.string().max(2000).optional().default(""),
});

router.post("/quotations/:quoteNo/convert", validate(convertSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/quotation-followup/quotations/${encodeURIComponent(req.params.quoteNo)}/convert`, {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

const createTaskSchema = z.object({
  quote_no: z.string().optional(),
  customer_name: z.string().trim().min(1),
  customer_key: z.string().optional(),
  assigned_to: z.string().trim().min(1),
  due_date: z.string().min(1),
  priority: z.enum(["LOW", "MEDIUM", "HIGH"]).default("MEDIUM"),
  reason: z.string().max(2000).optional().default(""),
  notes: z.string().max(2000).optional().default(""),
  requires_external_contact: z.boolean().optional().default(false),
});

router.post("/tasks", validate(createTaskSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/quotation-followup/tasks", { ...req.body, role: req.user!.role, username: req.user!.username }));
  } catch (err) {
    next(err);
  }
});

router.get("/tasks", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/quotation-followup/tasks", { role: req.user!.role }));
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
      await pyClient.post(`/quotation-followup/tasks/${encodeURIComponent(req.params.taskId)}`, {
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
    res.json(await pyClient.get("/quotation-followup/config", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

const updateConfigSchema = z.object({
  default_validity_days: z.number().int().positive().optional(),
  expiry_warning_days: z.number().int().min(0).optional(),
  auto_task_days_after_send: z.number().int().min(0).optional(),
  default_follow_up_interval_days: z.number().int().positive().optional(),
  auto_task_creation_enabled: z.boolean().optional(),
});

router.post("/config", validate(updateConfigSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/quotation-followup/config", { ...req.body, role: req.user!.role, username: req.user!.username }));
  } catch (err) {
    next(err);
  }
});

// Manual trigger — same sweep the scheduler calls, md-only (a broader
// desk role can view the dashboard/tasks but not force a sweep).
router.post("/sweep", requireRole("md"), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/quotation-followup/sweep", { role: "md", username: req.user!.username, triggered_by: "manual" }));
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.
// GET is read-only; POST only ever queues to the local TEST MODE outbox
// (see fastapi_service/services/quotation_followup_service.py's own
// docstrings) — neither path can ever reach a real sender.
router.get("/draft-followups", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/quotation-followup/draft-followups", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.post("/queue-followup-drafts", async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/quotation-followup/queue-followup-drafts?role=${encodeURIComponent(req.user!.role)}`, {}));
  } catch (err) {
    next(err);
  }
});

export default router;
