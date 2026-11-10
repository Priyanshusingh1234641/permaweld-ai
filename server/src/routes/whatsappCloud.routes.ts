import crypto from "crypto";
import express, { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// MASTER TASK v4, Phase 6 — WhatsApp Cloud API. Built in full, kept
// structurally disabled (WHATSAPP_ENABLED=false by default — see
// agent_core/whatsapp_cloud/outbound_templates.py). The two webhook
// routes below have NO requireAuth — Meta cannot present a JWT; their
// real security boundary is the signature/token check done here,
// before anything is ever forwarded to FastAPI. Every other route is
// md-only.
const router = Router();

function verifySignature(rawBody: Buffer, signatureHeader: string | undefined, appSecret: string): boolean {
  if (!appSecret || !signatureHeader || !signatureHeader.startsWith("sha256=")) return false;
  const provided = signatureHeader.slice("sha256=".length).trim();
  const expected = crypto.createHmac("sha256", appSecret).update(rawBody).digest("hex");
  try {
    return crypto.timingSafeEqual(Buffer.from(provided, "hex"), Buffer.from(expected, "hex"));
  } catch {
    return false; // length mismatch (a malformed/wrong-length header) — never a real match
  }
}

// Meta's one-time GET subscription handshake — forwards the real
// hub.mode/hub.verify_token/hub.challenge query params to FastAPI,
// which checks them against WHATSAPP_VERIFY_TOKEN.
router.get("/webhook", async (req, res, next) => {
  try {
    const response = await pyClient.get<string>("/whatsapp-cloud/webhook/verify", {
      mode: req.query["hub.mode"],
      token: req.query["hub.verify_token"],
      challenge: req.query["hub.challenge"],
    });
    res.status(200).send(response);
  } catch (err) {
    next(err);
  }
});

// Every real delivery — express.raw() here (NOT the global
// express.json(), which app.ts explicitly skips for this exact path)
// captures the EXACT bytes Meta sent, required for a correct HMAC
// check. Only once the signature verifies does this parse the JSON
// and forward the parsed object to FastAPI.
router.post("/webhook", express.raw({ type: "*/*", limit: "5mb" }), async (req, res, next) => {
  try {
    const rawBody = req.body as Buffer;
    const signature = req.header("x-hub-signature-256");
    const appSecret = process.env.WHATSAPP_APP_SECRET || "";

    if (!verifySignature(rawBody, signature, appSecret)) {
      return res.status(403).json({ error: "invalid webhook signature" });
    }

    let payload: unknown;
    try {
      payload = JSON.parse(rawBody.toString("utf-8"));
    } catch {
      return res.status(400).json({ error: "invalid JSON body" });
    }

    const result = await pyClient.post("/whatsapp-cloud/webhook", payload);
    res.json(result);
  } catch (err) {
    next(err);
  }
});

router.use(requireAuth);
router.use(requireRole("md"));

router.get("/status", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/whatsapp-cloud/status", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/inbound", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/whatsapp-cloud/inbound", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

const queueOutboundSchema = z.object({
  template_name: z.string().trim().min(1),
  to_number: z.string().trim().min(1),
  params: z.record(z.string(), z.unknown()).optional().default({}),
});

router.post("/outbound/queue", validate(queueOutboundSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/whatsapp-cloud/outbound/queue", {
        role: req.user!.role,
        username: req.user!.username,
        template_name: req.body.template_name,
        to_number: req.body.to_number,
        params: req.body.params,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/outbound/drafts", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/whatsapp-cloud/outbound/drafts", { role: req.user!.role, status: req.query.status }));
  } catch (err) {
    next(err);
  }
});

router.post("/outbound/drafts/:draftId/approve", async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/whatsapp-cloud/outbound/drafts/${encodeURIComponent(req.params.draftId)}/approve`, {
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.post("/outbound/drafts/:draftId/reject", async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/whatsapp-cloud/outbound/drafts/${encodeURIComponent(req.params.draftId)}/reject`, {
        role: req.user!.role,
        username: req.user!.username,
        reason: typeof req.body?.reason === "string" ? req.body.reason : undefined,
      })
    );
  } catch (err) {
    next(err);
  }
});

export default router;
