import { NextFunction, Request, Response, Router } from "express";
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

router.get("/history", async (req, res, next) => {
  try {
    // Cache key is per-role: FastAPI's own GET /history filters by this
    // same real session role (never client-supplied) — a shared cache
    // key would otherwise serve desk1's filtered view to desk2 or vice
    // versa, whichever happened to populate the cache first.
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`quotation:history:${role}`, 30 * 1000, () => pyClient.get("/quotation/history", { role }));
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
  // Quotation number and date are both editable (2026-12-02, tender
  // desk). Only the length guard lives here — the real format,
  // uniqueness and renumbering rules are FastAPI's
  // (routers/quotation.py), which is also the layer that owns
  // quote_log.json, so there is exactly one authority on them rather
  // than two copies that can drift. On a create, blank = "allocate the
  // next auto number"/"today"; on an edit, blank = "leave unchanged".
  quote_no: z.string().max(60).optional(),
  quote_date: z.string().max(10).optional(),
});

// "Save Quotation" (no PDF) is deliberately more lenient than "Generate
// PDF": a draft is a work-in-progress save, so it must be saveable with
// zero or incomplete items — only generateSchema's own Generate-PDF path
// needs a real priced item to issue an actual document.
const saveSchema = generateSchema.extend({ items: z.array(itemSchema) });

// Both the real authenticated identity for the audit trail (actor) and
// for the ownership check every mutating FastAPI endpoint now enforces
// (acting_role) — never trusted from the original HTTP client, same
// rule saved_by already follows below.
function describeActor(req: Request): string {
  const u = req.user!;
  return u.name && u.name !== u.username ? `${u.username} (${u.role}) - ${u.name}` : `${u.username} (${u.role})`;
}

// A PDF response carries the quotation's own identity in headers, which
// a Blob body can't. X-Number-Warning is the non-blocking "this number
// doesn't match your usual pattern" hint — the quotation is already
// saved either way, so it is surfaced, never treated as an error.
function forwardQuotationHeaders(response: { headers: Record<string, any> }, res: Response) {
  res.set("Content-Type", "application/pdf");
  res.set("Content-Disposition", response.headers["content-disposition"]);
  if (response.headers["x-quote-no"]) res.set("X-Quote-No", response.headers["x-quote-no"]);
  // Node throws "Invalid character in header content" on anything outside
  // latin-1, which would turn a successfully generated PDF into a 500.
  // FastAPI already keeps this message ASCII; this is the backstop.
  if (response.headers["x-number-warning"]) {
    res.set("X-Number-Warning", String(response.headers["x-number-warning"]).replace(/[^\x20-\x7E]/g, ""));
  }
}

function unwrapPyError(err: any, res: Response, next: NextFunction) {
  if (err.response?.data) {
    const raw = Buffer.isBuffer(err.response.data) ? Buffer.from(err.response.data).toString() : err.response.data;
    // FastAPI only returns JSON for its own HTTPExceptions. An unhandled
    // exception there comes back as the plain text "Internal Server Error",
    // and the unguarded JSON.parse this used to do threw INSIDE the catch
    // block — so next() was never reached, no response was ever sent, and
    // the caller just hung until it timed out. Always answer with something.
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

router.post("/generate", validate(generateSchema), async (req, res, next) => {
  try {
    // saved_by is always the real server-side identity (req.user.role) —
    // never a client-supplied value — so Past Quotations' own "each desk
    // sees only what it saved" filter actually has something real to
    // filter on, same as rfq/draft's created_by.
    const response = await pyClient.postBinary("/quotation/generate", {
      ...req.body,
      saved_by: req.user!.role,
      acting_role: req.user!.role,
      actor: describeActor(req),
    });
    invalidate("quotation:");
    forwardQuotationHeaders(response, res);
    res.send(Buffer.from(response.data));
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// "Save Quotation" on the New Quotation screen — allocates the real
// quote number (same counter POST /generate uses) but never generates a
// PDF; status stays "draft" until Generate PDF is used.
router.post("/save", validate(saveSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/quotation/save", {
      ...req.body,
      saved_by: req.user!.role,
      acting_role: req.user!.role,
      actor: describeActor(req),
    });
    invalidate("quotation:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// "Save Changes" on the Edit screen — same quote_no, no PDF touched,
// status becomes/stays "draft". Registered BEFORE PUT /:quoteNo below so
// Express tries this more specific path first.
router.put("/:quoteNo/save", validate(saveSchema), async (req, res, next) => {
  try {
    const data = await pyClient.put(`/quotation/${encodeURIComponent(req.params.quoteNo)}/save`, {
      ...req.body,
      acting_role: req.user!.role,
      actor: describeActor(req),
    });
    invalidate("quotation:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// "Generate PDF" on the Edit screen — same quote_no, no new history
// entry, status becomes "final". POST /generate above always allocates
// the next quote number, which is exactly why "Edit" used to create a
// brand-new quotation instead of saving over the one being edited.
router.put("/:quoteNo", validate(generateSchema), async (req, res, next) => {
  try {
    const response = await pyClient.putBinary(`/quotation/${encodeURIComponent(req.params.quoteNo)}`, {
      ...req.body,
      acting_role: req.user!.role,
      actor: describeActor(req),
    });
    invalidate("quotation:");
    forwardQuotationHeaders(response, res);
    res.send(Buffer.from(response.data));
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

router.get("/download/:quoteNo", async (req, res, next) => {
  try {
    const response = await pyClient.getBinary(`/quotation/download/${encodeURIComponent(req.params.quoteNo)}`, { role: req.user!.role });
    res.set("Content-Type", "application/pdf");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    res.send(Buffer.from(response.data));
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

router.delete("/:quoteNo", async (req, res, next) => {
  try {
    await pyClient.delete(`/quotation/${encodeURIComponent(req.params.quoteNo)}?role=${encodeURIComponent(req.user!.role)}`);
    invalidate("quotation:");
    res.json({ status: "ok" });
  } catch (err: any) {
    unwrapPyError(err, res, next);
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
    forwardQuotationHeaders(response, res);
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
