import { NextFunction, Request, Response, Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

// Desk ownership for Sales Invoices (owner's 2026-12-03 clarification):
//
//   desk1 Sales (Lijo) — create and edit. This is their module.
//   desk2 Tender (Mani) — READ ONLY, and only the invoices that chain back
//                         to one of their own quotations (FastAPI scopes
//                         that by offer_no; Express cannot, since it does
//                         not read the stores).
//   desk3 Accounts      — READ ONLY, all invoices.
//   desk4 Stock         — no access.
//
// The router used to be requireRole("md","desk1"), so desk2 and desk3 had
// no access at all. Writes stay desk1 + md and are enforced AGAIN in
// FastAPI via agent_core.portal.permissions — defense in depth, not the
// only gate (see server/tests/routes.invoices.permissions.test.ts).
const salesWriters = requireRole("md", "desk1");
const salesReaders = requireRole("md", "desk1", "desk2", "desk3");

// Always the real session identity — never a client-supplied value, the
// same rule quotation.routes.ts and tender.routes.ts already follow.
function actorOf(req: Request): string {
  const u = req.user!;
  return u.name && u.name !== u.username ? `${u.username} (${u.role}) - ${u.name}` : `${u.username} (${u.role})`;
}

// FastAPI's messages here are written to be shown to the user as-is
// ("Invoice number PWL/INV/2026/001 already exists (client …)"), so they
// must reach the browser rather than being flattened to a generic 500.
// Guarded JSON.parse: a non-JSON body used to throw inside the catch and
// leave the request hanging with no response at all.
function unwrapPyError(err: any, res: Response, next: NextFunction) {
  if (err.response?.data) {
    const raw = Buffer.isBuffer(err.response.data) ? Buffer.from(err.response.data).toString() : err.response.data;
    let detail: unknown = raw;
    if (typeof raw === "string") {
      try {
        detail = JSON.parse(raw);
      } catch {
        detail = { detail: raw || "The server rejected this request." };
      }
    }
    return res.status(err.response.status).json(detail);
  }
  next(err);
}

// States + GST state codes + GST rates + payment statuses, so none of it
// is hard-coded in the frontend.
router.get("/meta", salesReaders, async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("invoices:meta", 5 * 60 * 1000, () => pyClient.get("/invoices/meta"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

router.get("/next-number", salesWriters, async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/invoices/next-number"));
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// The searchable "pick an Awarded entry" list. desk1 needs it to raise an
// invoice; it is Awarded data, so the FastAPI side gates it on the
// Awarded module's own read permission.
router.get("/awarded", salesReaders, async (req, res, next) => {
  try {
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`invoices:awarded:${role}`, 30 * 1000, () =>
      pyClient.get("/invoices/awarded", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

router.get("", salesReaders, async (req, res, next) => {
  try {
    // Per-role cache key: FastAPI filters this list on the same real
    // session role, so a shared key would serve desk2's scoped view to
    // desk1 or vice versa — whichever populated the cache first.
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`invoices:list:${role}`, 30 * 1000, () =>
      pyClient.get("/invoices", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

const itemSchema = z.object({
  desc: z.string().min(1),
  hsn: z.string().optional(),
  qty: z.number().positive(),
  unit: z.string().optional(),
  rate: z.number(),
});

const invoiceSchema = z.object({
  invoice_no: z.string().max(60).optional(),
  invoice_date: z.string().min(1),
  client_name: z.string().min(1),
  address: z.string().optional(),
  city: z.string().optional(),
  pincode: z.string().optional(),
  state: z.string().optional(),
  state_code: z.string().optional(),
  client_gstin: z.string().optional(),
  po_no: z.string().optional(),
  po_date: z.string().optional(),
  type_of_supply: z.string().optional(),
  offer_no: z.string().optional(),
  items: z.array(itemSchema).min(1),
  // "Apply GST" toggle and the rate dropdown. The real validation (the
  // 0/5/12/18/28 list) lives in agent_core.portal.gst, which owns the
  // calculation — one authority, not two copies that can drift.
  apply_gst: z.boolean().optional(),
  gst_rate: z.number().optional(),
  payment_status: z.string().optional(),
  paid_amount: z.number().optional(),
  paid_date: z.string().optional(),
  // MASTER TASK v3, Part 7 — duplicate-invoice guard. Omitted/false means
  // "reject a real duplicate invoice_no"; the human must explicitly resend
  // with this true to confirm an intentional overwrite.
  confirm_duplicate: z.boolean().optional(),
});

router.post("", salesWriters, validate(invoiceSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/invoices", {
      ...req.body,
      acting_role: req.user!.role,
      actor: actorOf(req),
    });
    invalidate("stock:");
    invalidate("overview:");
    invalidate("invoices:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

const paymentSchema = z.object({
  payment_status: z.string().min(1),
  paid_amount: z.number().optional(),
  paid_date: z.string().optional(),
});

// Payment status on its own route: it is the one field that changes after
// an invoice is issued, and routing it through POST "" would re-run the
// duplicate guard against the invoice's own number.
router.put("/:invoiceNo/payment", salesWriters, validate(paymentSchema), async (req, res, next) => {
  try {
    const data = await pyClient.put(`/invoices/${encodeURIComponent(req.params.invoiceNo)}/payment`, {
      ...req.body,
      acting_role: req.user!.role,
      actor: actorOf(req),
    });
    invalidate("invoices:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// Registered LAST: ":invoiceNo" would otherwise swallow /meta,
// /next-number and /awarded above.
router.get("/:invoiceNo", salesReaders, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/invoices/${encodeURIComponent(req.params.invoiceNo)}`, { role: req.user!.role }));
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

export default router;
