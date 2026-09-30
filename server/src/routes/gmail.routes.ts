import { Router } from "express";
import { z } from "zod";
import { env } from "../config/env";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();

const VALID_ROLES = ["md", "desk1", "desk2", "desk3"];

router.use(requireAuth);
router.use(requireRole("md","desk1","desk2","desk3"));

router.get("/status/:role", async (req, res, next) => {
  try {
    if (!VALID_ROLES.includes(req.params.role)) return res.status(400).json({ error: "Invalid role" });
    res.json(await pyClient.get(`/gmail/status/${req.params.role}`));
  } catch (err) {
    next(err);
  }
});

// Redirect the browser straight to FastAPI (127.0.0.1, same machine in dev),
// which itself redirects to Google's consent screen. This must be a real
// browser navigation, not a JSON fetch — the OAuth dance can't go through
// the shared-secret-gated JSON proxy pattern used elsewhere.
router.get("/connect/:role", (req, res) => {
  if (!VALID_ROLES.includes(req.params.role)) return res.status(400).json({ error: "Invalid role" });
  res.redirect(`${env.fastapiUrl}/gmail/connect/${req.params.role}`);
});

router.get("/emails/:role", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/gmail/emails/${req.params.role}`, { max_results: req.query.max_results, unread_only: req.query.unread_only }));
  } catch (err) {
    next(err);
  }
});

router.get("/search/:role", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/gmail/search/${req.params.role}`, { query: req.query.query, max_results: req.query.max_results }));
  } catch (err) {
    next(err);
  }
});

router.get("/stats/:role", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/gmail/stats/${req.params.role}`));
  } catch (err) {
    next(err);
  }
});

const categorizeSchema = z.object({ subject: z.string(), body: z.string() });

router.post("/categorize/:role", validate(categorizeSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/categorize/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

const replySchema = z.object({ email: z.record(z.string(), z.unknown()), tone: z.string().optional(), extra_context: z.string().optional() });

router.post("/generate-reply/:role", validate(replySchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/generate-reply/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

const sendReplySchema = z.object({
  email_id: z.string(), thread_id: z.string(), to_email: z.string().email(), subject: z.string(), body: z.string(),
});

router.post("/send-reply/:role", validate(sendReplySchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/send-reply/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

const sendEmailSchema = z.object({ to_email: z.string().email(), subject: z.string(), body: z.string() });

router.post("/send/:role", validate(sendEmailSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/send/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

router.post("/mark-read/:role/:emailId", async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/mark-read/${req.params.role}/${req.params.emailId}`));
  } catch (err) {
    next(err);
  }
});

export default router;
