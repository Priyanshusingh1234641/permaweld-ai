import FormData from "form-data";
import axios from "axios";
import multer from "multer";
import { Router } from "express";
import { z } from "zod";
import { env } from "../config/env";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk2"));

const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 15 * 1024 * 1024 } });

router.get("/years", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:years", 5 * 60 * 1000, () => pyClient.get("/tender/years"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const yearQuery = z.object({ year: z.string().optional() });

router.get("/overview", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`tender:overview:${year ?? "all"}`, 5 * 60 * 1000, () =>
      pyClient.get("/tender/overview", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/data", validate(yearQuery, "query"), async (req, res, next) => {
  try {
    const { year } = req.query as unknown as z.infer<typeof yearQuery>;
    const { value, hit } = await getOrSet(`tender:data:${year ?? "all"}`, 5 * 60 * 1000, () =>
      pyClient.get("/tender/data", { year })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/meta", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/meta"));
  } catch (err) {
    next(err);
  }
});

router.get("/saved", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:saved", 30 * 1000, () => pyClient.get("/tender/saved"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

// Phase 68 production audit (S4) — this endpoint previously had zero
// schema validation at either layer (Express passed req.body straight
// through; FastAPI's save_tender_entry took a bare `dict`, only checking
// offer_no/client_name presence before persisting the ENTIRE raw body into
// tenders.json). Mirrors TenderRecord (next-app/types/tender.ts) — the
// real shape the one existing caller (saveTender in next-app/lib/api/
// tender.ts) already sends — so this is additive validation, not a
// behavior change for any legitimate caller. Only offer_no/client_name
// are required, matching FastAPI's own existing requirement; everything
// else stays optional/coerced to avoid rejecting a real, working request
// shape this schema simply hadn't been written for yet.
const savedTenderEntry = z.object({
  offer_no: z.string().trim().min(1),
  client_name: z.string().trim().min(1),
  date: z.string().optional(),
  category: z.string().optional(),
  address: z.string().optional(),
  state: z.string().optional(),
  tender_value: z.coerce.number().optional(),
  status: z.string().optional(),
  validity: z.string().optional(),
  remarks: z.string().optional(),
  product_type: z.string().optional(),
  quantity: z.string().optional(),
  unit: z.string().optional(),
  service_type: z.string().optional(),
  audit_type: z.string().optional(),
  no_audits: z.string().optional(),
});

router.post("/saved", validate(savedTenderEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/tender/saved", req.body);
    invalidate("tender:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.delete("/saved/:offerNo", async (req, res, next) => {
  try {
    const data = await pyClient.delete(`/tender/saved/${encodeURIComponent(req.params.offerNo)}`);
    invalidate("tender:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/awarded", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:awarded", 30 * 1000, () => pyClient.get("/tender/awarded"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

// Phase 68 production audit (S4) — same gap, mirrors AwardedRecord
// (next-app/types/tender.ts), the shape saveAwardedTender already sends.
// Only offer_no is required, matching FastAPI's own existing requirement.
const awardedTenderEntry = z.object({
  offer_no: z.string().trim().min(1),
  category: z.string().optional(),
  client_name: z.string().optional(),
  address: z.string().optional(),
  awarded_value: z.coerce.number().optional(),
  po_no: z.string().optional(),
  po_date: z.string().optional(),
  service_type: z.string().optional(),
  type_of_audit: z.string().optional(),
  no_of_audits: z.string().optional(),
  po_validity: z.string().optional(),
  frequency: z.string().optional(),
  scope: z.string().optional(),
  location: z.string().optional(),
  remarks: z.string().optional(),
});

router.post("/awarded", validate(awardedTenderEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/tender/awarded", req.body);
    invalidate("tender:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v4, Phase 4 — Tender Parser. role/username always come
// from the verified JWT, never the request body.
router.post("/parse", upload.single("file"), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: "No file uploaded" });

    const form = new FormData();
    form.append("file", req.file.buffer, { filename: req.file.originalname });

    const params = new URLSearchParams({ role: req.user!.role, username: req.user!.username });
    const response = await axios.post(`${env.fastapiUrl}/tender/parse?${params.toString()}`, form, {
      headers: { ...form.getHeaders(), "x-internal-secret": env.fastapiSharedSecret },
      timeout: 60000,
    });
    res.json(response.data);
  } catch (err) {
    next(err);
  }
});

router.get("/drafts", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/drafts", { role: req.user!.role, status: req.query.status }));
  } catch (err) {
    next(err);
  }
});

router.get("/drafts/:draftId", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/tender/drafts/${encodeURIComponent(req.params.draftId)}`, { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.post("/drafts/:draftId/approve", validate(savedTenderEntry), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/tender/drafts/${encodeURIComponent(req.params.draftId)}/approve`, {
        role: req.user!.role,
        username: req.user!.username,
        entry: req.body,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.post("/drafts/:draftId/reject", async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/tender/drafts/${encodeURIComponent(req.params.draftId)}/reject`, {
        role: req.user!.role,
        username: req.user!.username,
        reason: typeof req.body?.reason === "string" ? req.body.reason : undefined,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/deadlines/upcoming", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/deadlines/upcoming", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

export default router;
