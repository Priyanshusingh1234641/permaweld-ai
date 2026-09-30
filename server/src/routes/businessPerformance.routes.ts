import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 60 — Business Performance Intelligence & Executive Decision
// Support. md-only throughout — matches agent_core.business_intelligence.
// service and agent_core.action_center.service's own existing gate (never
// broadened). role/username always come from the verified JWT, never
// trusted from the request body.
const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/overview", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/business-performance/overview", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/period-comparison", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/business-performance/period-comparison", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/driver-analysis", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/business-performance/driver-analysis", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/report", async (req, res, next) => {
  try {
    const response = await pyClient.getBinary("/business-performance/report", { role: req.user!.role });
    res.set("Content-Type", "application/pdf");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    res.send(Buffer.from(response.data));
  } catch (err) {
    next(err);
  }
});

const createTaskSchema = z.object({
  subject: z.string().trim().min(1),
  related_reference: z.string().max(200).optional(),
  related_amount: z.number().optional(),
  assigned_to: z.string().trim().min(1),
  due_date: z.string().min(1),
  priority: z.enum(["LOW", "MEDIUM", "HIGH"]).default("MEDIUM"),
  reason: z.string().max(2000).optional().default(""),
  notes: z.string().max(2000).optional().default(""),
});

router.post("/tasks", validate(createTaskSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/business-performance/tasks", { ...req.body, role: req.user!.role, username: req.user!.username }));
  } catch (err) {
    next(err);
  }
});

router.get("/tasks", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/business-performance/tasks", { role: req.user!.role }));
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
      await pyClient.post(`/business-performance/tasks/${encodeURIComponent(req.params.taskId)}`, {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

export default router;
