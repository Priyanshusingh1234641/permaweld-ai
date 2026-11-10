import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk1","desk2"));

router.get("/next-number", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/quotation/next-number"));
  } catch (err) {
    next(err);
  }
});

router.get("/history", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("quotation:history", 30 * 1000, () => pyClient.get("/quotation/history"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/intelligence-summary", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("quotation:intelligence-summary", 30 * 1000, () => pyClient.get("/quotation/intelligence-summary"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const itemSchema = z.object({
  sn_no: z.string().optional(),
  product: z.string().optional(),
  description: z.string().optional(),
  qty: z.number(),
  uom: z.string().optional(),
  hsn: z.string().optional(),
  rate: z.number(),
});

const clientSchema = z.object({
  name: z.string().min(1),
  address: z.string().optional(),
  city: z.string().optional(),
  state: z.string().optional(),
  pincode: z.string().optional(),
  gstin: z.string().optional(),
  state_code: z.string().optional(),
});

const generateSchema = z.object({
  category: z.string().optional(),
  client: clientSchema,
  items: z.array(itemSchema).min(1),
  add_pf: z.boolean().optional(),
  terms: z.array(z.string()).optional(),
  scope: z.string().optional(),
  saved_by: z.string().optional(),
});

router.post("/generate", validate(generateSchema), async (req, res, next) => {
  try {
    const response = await pyClient.postBinary("/quotation/generate", req.body);
    invalidate("quotation:");
    res.set("Content-Type", "application/pdf");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    res.send(Buffer.from(response.data));
  } catch (err: any) {
    if (err.response?.data) {
      const detail = JSON.parse(Buffer.from(err.response.data).toString());
      return res.status(err.response.status).json(detail);
    }
    next(err);
  }
});

router.get("/download/:quoteNo", async (req, res, next) => {
  try {
    const response = await pyClient.getBinary(`/quotation/download/${encodeURIComponent(req.params.quoteNo)}`);
    res.set("Content-Type", "application/pdf");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    res.send(Buffer.from(response.data));
  } catch (err) {
    next(err);
  }
});

router.delete("/:quoteNo", async (req, res, next) => {
  try {
    await pyClient.delete(`/quotation/${encodeURIComponent(req.params.quoteNo)}`);
    invalidate("quotation:");
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

// Smart RFQ Quote Agent — MASTER TASK v4, Phase 1. Draft creation stays
// open to the whole router's own QUOTATION_ROLES (md/desk1/desk2, same
// as every route above); approve/reject are md-only, enforced here AND
// again on the FastAPI side (same defense-in-depth convention
// stock.routes.ts's dispatch ledger already uses) — `role`/`decided_by`
// are always the real server-side identity (req.user), never a
// client-supplied value.
const requireMdOnly = requireRole("md");

const rfqDraftSchema = z.object({ rfq_text: z.string().min(1) });

router.post("/rfq/draft", validate(rfqDraftSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/quotation/rfq/draft", {
      role: req.user!.role,
      rfq_text: req.body.rfq_text,
      created_by: req.user!.username,
    });
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/rfq/drafts", async (req, res, next) => {
  try {
    const status = typeof req.query.status === "string" ? req.query.status : undefined;
    res.json(await pyClient.get("/quotation/rfq/drafts", status ? { status } : undefined));
  } catch (err) {
    next(err);
  }
});

router.get("/rfq/drafts/:draftId", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/quotation/rfq/drafts/${encodeURIComponent(req.params.draftId)}`));
  } catch (err) {
    next(err);
  }
});

const rfqDecisionSchema = z.object({
  client: clientSchema.optional(),
  overrides: z.record(z.string(), z.number()).optional(),
  terms: z.array(z.string()).optional(),
  scope: z.string().optional(),
  add_pf: z.boolean().optional(),
});

router.post("/rfq/drafts/:draftId/approve", requireMdOnly, validate(rfqDecisionSchema), async (req, res, next) => {
  try {
    const response = await pyClient.postBinary(
      `/quotation/rfq/drafts/${encodeURIComponent(req.params.draftId)}/approve`,
      { role: req.user!.role, decided_by: req.user!.username, ...req.body }
    );
    invalidate("quotation:");
    res.set("Content-Type", "application/pdf");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    if (response.headers["x-quote-no"]) res.set("X-Quote-No", response.headers["x-quote-no"]);
    res.send(Buffer.from(response.data));
  } catch (err: any) {
    if (err.response?.data) {
      const detail = JSON.parse(Buffer.from(err.response.data).toString());
      return res.status(err.response.status).json(detail);
    }
    next(err);
  }
});

router.post("/rfq/drafts/:draftId/reject", requireMdOnly, async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/quotation/rfq/drafts/${encodeURIComponent(req.params.draftId)}/reject`, {
        role: req.user!.role,
        decided_by: req.user!.username,
        reason: typeof req.body?.reason === "string" ? req.body.reason : undefined,
      })
    );
  } catch (err) {
    next(err);
  }
});

export default router;
