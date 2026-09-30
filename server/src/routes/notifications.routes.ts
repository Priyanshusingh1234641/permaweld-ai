import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/whatsapp-status", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/notifications/whatsapp-status"));
  } catch (err) {
    next(err);
  }
});

const whatsappSchema = z.object({ message: z.string().min(1), to_number: z.string().optional() });

router.post("/send-whatsapp", validate(whatsappSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/notifications/send-whatsapp", req.body));
  } catch (err) {
    next(err);
  }
});

const emailSchema = z.object({
  to_emails: z.array(z.string().email()).min(1),
  subject: z.string().min(1),
  body_text: z.string().min(1),
});

router.post("/send-email", validate(emailSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/notifications/send-email", req.body));
  } catch (err) {
    next(err);
  }
});

const dailyBriefingSchema = z.object({
  to_emails: z.array(z.string().email()).min(1),
});

// Phase 12, Part 8 — MANUAL TRIGGER ONLY. An MD must explicitly click send
// and explicitly provide who receives it, every time — never a scheduled
// job, never a default/env recipient list. Kill-Switch checked server-side
// (fastapi_service/routers/notifications.py::send_daily_briefing).
router.post("/send-daily-briefing", validate(dailyBriefingSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/notifications/send-daily-briefing", req.body));
  } catch (err) {
    next(err);
  }
});

const stockReportSchema = z.object({
  email_list: z.array(z.string().email()).optional(),
  category: z.string().optional(),
  send_email: z.boolean().optional(),
  send_whatsapp: z.boolean().optional(),
  to_number: z.string().optional(),
});

router.post("/send-stock-report", validate(stockReportSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/notifications/send-stock-report", req.body));
  } catch (err) {
    next(err);
  }
});

export default router;
