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

// Phase 98 — Stock module -> Sales tab -> "Import Sales/Dispatch Excel".
// Same multer+FormData+axios proxy shape docReader.routes.ts's own
// /extract already uses for a file upload — not a new upload mechanism.
// Gated to the same roles that can already create a sales entry manually
// (SALES_ROLES in next-app/lib/domain/roles.ts = md, desk1) — this import
// writes the same kind of record /data-entry/sales already writes, so it
// gets the same authority, not a broader one just because its UI entry
// point lives on the Stock page.
const requireSalesImportRole = requireRole("md", "desk1");
const salesImportUpload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 10 * 1024 * 1024 } });

async function proxySalesImportFile(
  path: string,
  req: import("express").Request,
  res: import("express").Response,
  next: import("express").NextFunction,
  extraFields?: Record<string, string>
): Promise<boolean> {
  try {
    if (!req.file) {
      res.status(400).json({ error: "No file uploaded" });
      return false;
    }
    const form = new FormData();
    form.append("file", req.file.buffer, { filename: req.file.originalname });
    for (const [k, v] of Object.entries(extraFields ?? {})) form.append(k, v);

    const response = await axios.post(`${env.fastapiUrl}${path}`, form, {
      headers: { ...form.getHeaders(), "x-internal-secret": env.fastapiSharedSecret },
      timeout: 120000, // a large workbook's parse+write can genuinely take longer than the default 60s
    });
    res.json(response.data);
    return true;
  } catch (err) {
    next(err);
    return false;
  }
}

router.post("/sales-import/preview", requireSalesImportRole, salesImportUpload.single("file"), async (req, res, next) => {
  await proxySalesImportFile("/data-entry/sales-import/preview", req, res, next);
});

router.post("/sales-import/commit", requireSalesImportRole, salesImportUpload.single("file"), async (req, res, next) => {
  const ok = await proxySalesImportFile("/data-entry/sales-import/commit", req, res, next, { username: req.user!.username });
  if (ok) {
    invalidate("data-entry:entries:");
    invalidate("data-entry:meta");
  }
});

// Phase 73B — "md","desk3" determined from next-app/lib/domain/data-entry-
// tabs.ts's tabsForRole() (the "Outstanding Update" tab is shown only to
// desk3 and md) and cross-confirmed against ACCOUNTS_ROLES
// (next-app/lib/domain/roles.ts), the same role pair every other
// accounts/outstanding route and page already uses (accounts.routes.ts,
// outstandingIntelligence.routes.ts, collectionIntelligence.routes.ts,
// /outstanding, /cash-flow, /gst, /pnl, /salary). Scoped to exactly these
// two routes — not file-wide — since sales/billing/tender/stock each have
// their own different per-tab role set (desk1/desk2/desk4) that this
// phase does not touch.
const requireAccountsRole = requireRole("md", "desk3");

const entriesQuery = z.object({ show: z.string().min(1).optional() });

router.get("/entries", validate(entriesQuery, "query"), async (req, res, next) => {
  try {
    const { show } = req.query as unknown as z.infer<typeof entriesQuery>;
    const key = `data-entry:entries:${show ?? "all"}`;
    const { value, hit } = await getOrSet(key, 30 * 1000, () => pyClient.get("/data-entry/entries", { show }));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/meta", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("data-entry:meta", 60 * 1000, () => pyClient.get("/data-entry/meta"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/outstanding-summary", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("data-entry:outstanding-summary", 60 * 1000, () =>
      pyClient.get("/data-entry/outstanding-summary")
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/client-list-for-outstanding", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("data-entry:client-list-outstanding", 60 * 1000, () =>
      pyClient.get("/data-entry/client-list-for-outstanding")
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/tender-submissions", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("data-entry:tender-submissions", 15 * 1000, () =>
      pyClient.get("/data-entry/tender-submissions")
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const dupSalesQuery = z.object({ voucher_no: z.string().optional(), client_name: z.string().optional(), entry_date: z.string().optional() });
router.get("/check-duplicate/sales", validate(dupSalesQuery, "query"), async (req, res, next) => {
  try {
    res.json(await pyClient.get("/data-entry/check-duplicate/sales", req.query as Record<string, unknown>));
  } catch (err) {
    next(err);
  }
});

const dupBillingQuery = z.object({ invoice_no: z.string().optional(), client_name: z.string().optional() });
router.get("/check-duplicate/billing", validate(dupBillingQuery, "query"), async (req, res, next) => {
  try {
    res.json(await pyClient.get("/data-entry/check-duplicate/billing", req.query as Record<string, unknown>));
  } catch (err) {
    next(err);
  }
});

const dupTenderQuery = z.object({ client_name: z.string().optional(), ref_no: z.string().optional() });
router.get("/check-duplicate/tender", validate(dupTenderQuery, "query"), async (req, res, next) => {
  try {
    res.json(await pyClient.get("/data-entry/check-duplicate/tender", req.query as Record<string, unknown>));
  } catch (err) {
    next(err);
  }
});

const dupQuotationQuery = z.object({ client_name: z.string().optional(), entry_date: z.string().optional(), grand_total: z.string().optional() });
router.get("/check-duplicate/quotation", validate(dupQuotationQuery, "query"), async (req, res, next) => {
  try {
    res.json(await pyClient.get("/data-entry/check-duplicate/quotation", req.query as Record<string, unknown>));
  } catch (err) {
    next(err);
  }
});

// Phase 73B
const dupOutstandingQuery = z.object({ client_name: z.string().optional(), payment_date: z.string().optional(), amount_received: z.string().optional() });
router.get("/check-duplicate/outstanding", requireAccountsRole, validate(dupOutstandingQuery, "query"), async (req, res, next) => {
  try {
    res.json(await pyClient.get("/data-entry/check-duplicate/outstanding", req.query as Record<string, unknown>));
  } catch (err) {
    next(err);
  }
});

const salesEntry = z.object({
  date: z.string().min(1),
  client_name: z.string().min(1),
  entry_type: z.string().optional(),
  product: z.string().optional(),
  voucher_no: z.string().optional(),
  salesperson: z.string().optional(),
  narration: z.string().optional(),
  quantity: z.number().min(0),
  rate: z.number().min(0),
  state: z.string().optional(),
  gst_pct: z.number().min(0).max(28).optional(),
});

router.post("/sales", validate(salesEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/sales", { ...req.body, username: req.user!.username });
    invalidate("data-entry:entries:");
    invalidate("data-entry:meta");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v3, Part 7 — "voice entry with tap-to-save." Never writes
// anything — only returns a draft set of fields for the frontend to
// pre-fill. Saving still only ever happens via the real human tapping
// the existing "Save Sales Entry" button (POST /sales above).
const voiceParseSales = z.object({ transcript: z.string().min(1) });

router.post("/voice-parse/sales", validate(voiceParseSales), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/voice-parse/sales", req.body);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const billingEntry = z.object({
  date: z.string().min(1),
  job_from: z.string().min(1),
  job_to: z.string().min(1),
  client_name: z.string().min(1),
  po_no: z.string().optional(),
  centre: z.string().optional(),
  invoice_no: z.string().min(1),
  amount: z.number().min(0),
  service_type: z.string().optional(),
  executed_by: z.string().optional(),
  days: z.number().int().min(0).optional(),
  payment_status: z.string().optional(),
  payment_received_date: z.string().optional(),
});

router.post("/billing", validate(billingEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/billing", { ...req.body, username: req.user!.username });
    invalidate("data-entry:entries:");
    invalidate("data-entry:meta");
    invalidate("data-entry:outstanding-summary");
    invalidate("data-entry:client-list-outstanding");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const tenderEntry = z.object({
  date: z.string().min(1),
  client_name: z.string().min(1),
  entry_type: z.string().optional(),
  product: z.string().optional(),
  tender_value: z.number().positive(),
  ref_no: z.string().optional(),
  quantity: z.number().min(0).optional(),
  po_status: z.string().optional(),
  po_number: z.string().optional(),
  po_date: z.string().optional(),
  employee: z.string().optional(),
  notes: z.string().optional(),
});

router.post("/tender", validate(tenderEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/tender", { ...req.body, username: req.user!.username });
    invalidate("data-entry:entries:");
    invalidate("data-entry:meta");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const stockInEntry = z.object({
  date: z.string().min(1),
  category: z.string().optional(),
  product: z.string().min(1),
  pack: z.string().optional(),
  qty_received: z.number().positive(),
  supplier: z.string().optional(),
  invoice_no: z.string().optional(),
  remarks: z.string().optional(),
});

router.post("/stock-in", validate(stockInEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/stock-in", { ...req.body, username: req.user!.username });
    invalidate("data-entry:entries:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const stockDispatchEntry = z.object({
  date: z.string().min(1),
  category: z.string().optional(),
  product: z.string().min(1),
  client_name: z.string().min(1),
  place: z.string().optional(),
  qty_dispatched: z.number().positive(),
  invoice_no: z.string().optional(),
  courier: z.string().optional(),
  docket_no: z.string().optional(),
  remarks: z.string().optional(),
});

router.post("/stock-dispatch", validate(stockDispatchEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/stock-dispatch", { ...req.body, username: req.user!.username });
    invalidate("data-entry:entries:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const tenderSubmissionEntry = z.object({
  submission_date: z.string().min(1),
  client_name: z.string().min(1),
  tender_ref: z.string().optional(),
  tender_title: z.string().optional(),
  tender_value: z.number().optional(),
  deadline: z.string().min(1),
  submission_status: z.string().optional(),
  submission_mode: z.string().optional(),
  submitted_by: z.string().optional(),
  remarks: z.string().optional(),
});

router.post("/tender-submission", validate(tenderSubmissionEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/tender-submission", { ...req.body, username: req.user!.username });
    invalidate("data-entry:entries:");
    invalidate("data-entry:tender-submissions");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const outstandingUpdateEntry = z.object({
  payment_date: z.string().min(1),
  client_name: z.string().min(1),
  invoice_no: z.string().optional(),
  amount_received: z.number().positive(),
  payment_mode: z.string().optional(),
  transaction_no: z.string().optional(),
  remarks: z.string().optional(),
});

router.post("/outstanding-update", requireAccountsRole, validate(outstandingUpdateEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/data-entry/outstanding-update", req.body);
    invalidate("data-entry:entries:");
    invalidate("data-entry:outstanding-summary");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
