import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireMd } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { mask, readEnvKeys, updateEnvKeys } from "../services/envFile";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part 4
// — consolidated from 4 identical duplicate copies).

const WHATSAPP_KEYS = ["WHATSAPP_TO", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM", "GREENAPI_ID", "GREENAPI_TOKEN", "WHATSAPP_PHONE", "WHATSAPP_APIKEY"];
const EMAIL_KEYS = ["GMAIL_USER", "GMAIL_APP_PASSWORD", "ALERT_TO_EMAIL", "REPORT_EMAIL_TO"];
const SECRET_KEYS = new Set(["TWILIO_AUTH_TOKEN", "GREENAPI_TOKEN", "WHATSAPP_APIKEY", "GMAIL_APP_PASSWORD"]);

router.get("/whatsapp", requireMd, async (_req, res, next) => {
  try {
    const raw = readEnvKeys(WHATSAPP_KEYS);
    const masked = Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, SECRET_KEYS.has(k) ? mask(v) : v]));
    const providerStatus = await pyClient.get("/notifications/whatsapp-status");
    res.json({ config: masked, status: providerStatus });
  } catch (err) {
    next(err);
  }
});

const whatsappSchema = z.object({
  WHATSAPP_TO: z.string().optional(),
  TWILIO_ACCOUNT_SID: z.string().optional(),
  TWILIO_AUTH_TOKEN: z.string().optional(),
  TWILIO_WHATSAPP_FROM: z.string().optional(),
  GREENAPI_ID: z.string().optional(),
  GREENAPI_TOKEN: z.string().optional(),
  WHATSAPP_PHONE: z.string().optional(),
  WHATSAPP_APIKEY: z.string().optional(),
});

router.post("/whatsapp", requireMd, validate(whatsappSchema), (req, res) => {
  // Only write keys the user actually provided a non-empty value for, so a
  // blank field never accidentally overwrites an existing configured secret.
  const updates = Object.fromEntries(Object.entries(req.body).filter(([, v]) => v));
  updateEnvKeys(updates as Record<string, string>);
  res.json({ status: "ok" });
});

router.get("/email", requireMd, (_req, res) => {
  const raw = readEnvKeys(EMAIL_KEYS);
  const masked = Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, SECRET_KEYS.has(k) ? mask(v) : v]));
  res.json({ config: masked });
});

const emailSchema = z.object({
  GMAIL_USER: z.string().optional(),
  GMAIL_APP_PASSWORD: z.string().optional(),
  ALERT_TO_EMAIL: z.string().optional(),
  REPORT_EMAIL_TO: z.string().optional(),
});

router.post("/email", requireMd, validate(emailSchema), (req, res) => {
  const updates = Object.fromEntries(Object.entries(req.body).filter(([, v]) => v));
  updateEnvKeys(updates as Record<string, string>);
  res.json({ status: "ok" });
});

export default router;
