import FormData from "form-data";
import { Router } from "express";
import multer from "multer";
import { z } from "zod";
import { env } from "../config/env";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";
import axios from "axios";

const router = Router();
router.use(requireAuth);

// Invoice/PO extraction stays at its original md/desk1/desk2/desk3 gate
// — applied per-route (not router-wide) so the new Challan Vision OCR
// routes below (MASTER TASK v4, Phase 3) can use their own, desk4-
// inclusive gate without widening access to these pre-existing routes.
const requireInvoiceRole = requireRole("md", "desk1", "desk2", "desk3");

const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 15 * 1024 * 1024 } });

router.post("/extract", requireInvoiceRole, upload.single("file"), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: "No file uploaded" });

    const form = new FormData();
    form.append("file", req.file.buffer, { filename: req.file.originalname });

    const response = await axios.post(`${env.fastapiUrl}/doc-reader/extract`, form, {
      headers: { ...form.getHeaders(), "x-internal-secret": env.fastapiSharedSecret },
      timeout: 60000,
    });
    res.json(response.data);
  } catch (err) {
    next(err);
  }
});

const saveSchema = z.object({ data: z.record(z.string(), z.unknown()) });

router.post("/save-to-billing", requireInvoiceRole, validate(saveSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/doc-reader/save-to-billing", req.body));
  } catch (err) {
    next(err);
  }
});

router.post("/save-to-tender", requireInvoiceRole, validate(saveSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/doc-reader/save-to-tender", req.body));
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v4, Phase 3 — Challan Vision OCR. Allowed for desk4
// (Stock & Inventory) in addition to the router-level md/desk1/desk2/
// desk3 — a challan/gate pass is desk4's own domain document, the same
// broad authority POST /data-entry/stock-dispatch already has (no
// stricter gate than being authenticated at all). role/username always
// come from the verified JWT, never the request body.
const requireChallanRole = requireRole("md", "desk1", "desk2", "desk3", "desk4");

router.post("/extract-challan", requireChallanRole, upload.single("file"), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: "No file uploaded" });

    const form = new FormData();
    form.append("file", req.file.buffer, { filename: req.file.originalname });

    const params = new URLSearchParams({ role: req.user!.role, username: req.user!.username });
    const response = await axios.post(`${env.fastapiUrl}/doc-reader/extract-challan?${params.toString()}`, form, {
      headers: { ...form.getHeaders(), "x-internal-secret": env.fastapiSharedSecret },
      timeout: 60000,
    });
    res.json(response.data);
  } catch (err) {
    next(err);
  }
});

router.get("/challan-drafts", requireChallanRole, async (req, res, next) => {
  try {
    res.json(await pyClient.get("/doc-reader/challan-drafts", { role: req.user!.role, status: req.query.status }));
  } catch (err) {
    next(err);
  }
});

router.get("/challan-drafts/:draftId", requireChallanRole, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/doc-reader/challan-drafts/${encodeURIComponent(req.params.draftId)}`, { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

const challanDispatchEntrySchema = z.object({
  date: z.string().min(1),
  category: z.string().optional().default(""),
  product: z.string().trim().min(1),
  client_name: z.string().trim().min(1),
  place: z.string().optional().default(""),
  qty_dispatched: z.number().positive(),
  invoice_no: z.string().optional().default(""),
  courier: z.string().optional().default(""),
  docket_no: z.string().optional().default(""),
  remarks: z.string().optional().default(""),
});

const approveChallanDraftSchema = z.object({
  entries: z.array(challanDispatchEntrySchema).min(1),
});

router.post("/challan-drafts/:draftId/approve", requireChallanRole, validate(approveChallanDraftSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/doc-reader/challan-drafts/${encodeURIComponent(req.params.draftId)}/approve`, {
        role: req.user!.role,
        username: req.user!.username,
        entries: req.body.entries,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.post("/challan-drafts/:draftId/reject", requireChallanRole, async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/doc-reader/challan-drafts/${encodeURIComponent(req.params.draftId)}/reject`, {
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
