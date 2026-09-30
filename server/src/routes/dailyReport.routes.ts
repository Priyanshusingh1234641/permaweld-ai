import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 57 — Daily Business Intelligence & Automated PDF Reporting.
// MD-only throughout (Section 9) — same requireRole("md") gate every
// other MD-only router in this codebase already uses. role/username
// always come from the verified JWT (req.user), never trusted from the
// request body, matching every other authenticated write in this app.
const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/opening-balances", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/daily-report/opening-balances", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

const setOpeningBalancesSchema = z.object({
  effective_date: z.string().min(1),
  outstanding_total: z.number(),
  outstanding_by_customer: z.record(z.string(), z.number()).default({}),
  stock_by_product: z.record(z.string(), z.number()).default({}),
  source: z.string().min(1),
  verified: z.boolean().default(false),
  notes: z.string().default(""),
  confirm_overwrite: z.boolean().default(false),
});

router.post("/opening-balances", validate(setOpeningBalancesSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/daily-report/opening-balances", {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/config", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/daily-report/config", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

const updateConfigSchema = z.object({
  enabled: z.boolean().optional(),
  send_time: z.string().optional(),
  timezone: z.string().optional(),
  recipient_emails: z.array(z.string().email()).optional(),
  whatsapp_recipient: z.string().nullable().optional(),
  whatsapp_enabled: z.boolean().optional(),
  low_stock_threshold: z.number().optional(),
});

router.post("/config", validate(updateConfigSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/daily-report/config", {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/status", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/daily-report/status", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

router.get("/preview", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/daily-report/preview", { role: "md", date: req.query.date }));
  } catch (err) {
    next(err);
  }
});

router.get("/pdf", async (req, res, next) => {
  try {
    const { data, status } = await pyClient.getBinary("/daily-report/pdf", { role: "md", date: req.query.date });
    res.status(status).set("Content-Type", "application/pdf").send(Buffer.from(data));
  } catch (err) {
    next(err);
  }
});

const sendSchema = z.object({
  date: z.string().optional(),
  recipients: z.array(z.string().email()).optional(),
  channels: z.array(z.enum(["email", "whatsapp"])).optional(),
  is_test: z.boolean().default(false),
});

// The ONLY endpoint that can trigger a real delivery — same MD-only gate,
// plus the FastAPI layer's own kill-switch/enabled/idempotency checks
// (Section 10). A test send still requires an explicit recipient list
// (enforced again at the FastAPI layer) — never a configured default.
router.post("/send", validate(sendSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/daily-report/send", {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
        triggered_by: req.body.is_test ? "manual_test" : "manual",
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/delivery-history", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/daily-report/delivery-history", { role: "md", limit: req.query.limit }));
  } catch (err) {
    next(err);
  }
});

export default router;
