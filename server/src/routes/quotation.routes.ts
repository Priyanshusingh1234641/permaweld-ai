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

export default router;
