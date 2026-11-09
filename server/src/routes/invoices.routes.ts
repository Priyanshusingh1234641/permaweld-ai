import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
// login_dashboard.py's Invoice tab lives inside show_sales() (desk1's page),
// so desk1 needs the same access as md, not md-only.
router.use(requireRole("md", "desk1"));

router.get("/next-number", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/invoices/next-number"));
  } catch (err) {
    next(err);
  }
});

router.get("/awarded", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/invoices/awarded"));
  } catch (err) {
    next(err);
  }
});

router.get("", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/invoices"));
  } catch (err) {
    next(err);
  }
});

const itemSchema = z.object({ desc: z.string().min(1), qty: z.number().positive(), unit: z.string().optional(), rate: z.number() });

const invoiceSchema = z.object({
  invoice_no: z.string().optional(),
  invoice_date: z.string().min(1),
  client_name: z.string().min(1),
  state: z.string().optional(),
  po_no: z.string().optional(),
  items: z.array(itemSchema).min(1),
  gst_rate: z.number().optional(),
  // MASTER TASK v3, Part 7 — duplicate-invoice guard (fastapi_service/
  // routers/invoices.py). Omitted/false means "reject a real duplicate
  // invoice_no" — the human must explicitly resend with this true to
  // confirm an intentional overwrite.
  confirm_duplicate: z.boolean().optional(),
});

router.post("", validate(invoiceSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/invoices", req.body);
    invalidate("stock:");
    invalidate("overview:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
