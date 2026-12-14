import FormData from "form-data";
import axios from "axios";
import multer from "multer";
import { NextFunction, Response, Router } from "express";
import { z } from "zod";
import { env } from "../config/env";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

// Desk ownership — THE FINAL ACCESS MATRIX, urgent fix 2026-12-03
// (supersedes the earlier same-day version, which left Lijo clicking
// "Awarded" in the sidebar and landing on /unavailable — Bug 2 below).
//
//   desk2 Tender (Mani) — write on both tender tracking and Awarded.
//   desk1 Sales  (Lijo) — READ on both (list + view, no add/edit): can
//                         open the /tender page at all now, and can read
//                         the Awarded list to pick an entry for an
//                         invoice.
//   md                  — everything.
//
// `deskReaders` covers every tender-tracking AND Awarded GET — it is one
// name for one role set (md, desk2, desk1) precisely because Bug 2's
// real cause was TWO independently-named role lists (one gating this
// page's own GETs, a different one gating the sidebar link and the
// Awarded sub-tabs) that were edited separately and drifted apart.
// Writes stay desk2 + md, enforced AGAIN in FastAPI via
// agent_core.portal.permissions — defense in depth, not the only gate
// (see server/tests/routes.tender.permissions.test.ts).
const tenderDeskOnly = requireRole("md", "desk2");
const deskReaders = requireRole("md", "desk2", "desk1");

const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 15 * 1024 * 1024 } });

// Always the real session role — never a client-supplied value, same rule
// quotation.routes.ts already follows for saved_by/acting_role.
function actorOf(req: { user?: { username: string; role: string; name?: string } }): string {
  const u = req.user!;
  return u.name && u.name !== u.username ? `${u.username} (${u.role}) - ${u.name}` : `${u.username} (${u.role})`;
}

// The portal layer's 403/409 messages are written to be shown to the user
// as-is ("Offer number X is already awarded …", "You can view awarded
// entries but not change them — that is the desk2 desk's work"), so they
// must reach the browser instead of being flattened to a generic 500.
// Guarded JSON.parse for the same reason quotation.routes.ts needs it: a
// non-JSON body from FastAPI used to throw inside the catch and hang the
// request.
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

router.get("/years", deskReaders, async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tender:years", 5 * 60 * 1000, () => pyClient.get("/tender/years"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const yearQuery = z.object({ year: z.string().optional() });

router.get("/overview", deskReaders, validate(yearQuery, "query"), async (req, res, next) => {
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

router.get("/data", deskReaders, validate(yearQuery, "query"), async (req, res, next) => {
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

router.get("/meta", deskReaders, async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/meta"));
  } catch (err) {
    next(err);
  }
});

router.get("/saved", deskReaders, async (req, res, next) => {
  try {
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`tender:saved:${role}`, 30 * 1000, () =>
      pyClient.get("/tender/saved", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err: any) {
    unwrapPyError(err, res, next);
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
  // Mani's 21 May email asked for these; none were stored before.
  city: z.string().optional(),
  pincode: z.string().optional(),
  state_code: z.string().optional(),
  client_gstin: z.string().optional(),
  contact_person: z.string().optional(),
  phone: z.string().optional(),
  email: z.string().optional(),
  status_date: z.string().optional(),
  other_details: z.string().optional(),
  // Explicit create-vs-update, so saving a NEW entry can never silently
  // overwrite an existing one sharing its offer number (the bug this
  // replaces). The client says which it means; the server enforces it.
  is_update: z.boolean().optional(),
});

router.post("/saved", tenderDeskOnly, validate(savedTenderEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/tender/saved", {
      ...req.body,
      acting_role: req.user!.role,
      actor: actorOf(req),
    });
    invalidate("tender:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

router.delete("/saved/:offerNo", tenderDeskOnly, async (req, res, next) => {
  try {
    const qs = new URLSearchParams({ role: req.user!.role, actor: actorOf(req) });
    const data = await pyClient.delete(`/tender/saved/${encodeURIComponent(req.params.offerNo)}?${qs.toString()}`);
    invalidate("tender:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// The searchable Offer No. dropdown for the Awarded screen — number,
// client, date, value, plus already_awarded so the UI can warn BEFORE a
// duplicate award rather than after.
router.get("/offer-options", deskReaders, async (req, res, next) => {
  try {
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`tender:offer-options:${role}`, 30 * 1000, () =>
      pyClient.get("/tender/offer-options", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// Linked-records panel: Quotation <-> Awarded <-> Sales for one number.
router.get("/chain/:offerNo", deskReaders, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/tender/chain/${encodeURIComponent(req.params.offerNo)}`, { role: req.user!.role }));
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

router.get("/awarded", deskReaders, async (req, res, next) => {
  try {
    // Cache key is per-role: FastAPI filters on this same real session
    // role, so a shared key would serve one desk's view to another —
    // the same bug quotation.routes.ts's history cache already avoids.
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`tender:awarded:${role}`, 30 * 1000, () =>
      pyClient.get("/tender/awarded", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err: any) {
    unwrapPyError(err, res, next);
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
  state: z.string().optional(),
  state_code: z.string().optional(),
  awarded_value: z.coerce.number().optional(),
  po_no: z.string().optional(),
  po_date: z.string().optional(),
  // Product fields — Mani's 21 May email asked for these and the Awarded
  // form had none of them (service fields only).
  product_type: z.string().optional(),
  quantity: z.string().optional(),
  unit: z.string().optional(),
  delivery_date: z.string().optional(),
  // Service fields, incl. "Validity (from date - to date)" which used to
  // be a single "months" box.
  service_type: z.string().optional(),
  type_of_audit: z.string().optional(),
  no_of_audits: z.string().optional(),
  validity_from: z.string().optional(),
  validity_to: z.string().optional(),
  po_validity: z.string().optional(),
  frequency: z.string().optional(),
  scope: z.string().optional(),
  location: z.string().optional(),
  remarks: z.string().optional(),
  other_details: z.string().optional(),
  // Awarded-autofill bug, 2026-12-14 (Mani) - the quotation's line items,
  // carried through so a multi-line service or product award keeps every
  // line. Passthrough objects: the shape belongs to
  // agent_core/portal/linking.py's _line_items_of(), and a second
  // declaration here would be one more thing to drift.
  items: z.array(z.record(z.string(), z.unknown())).optional(),
  // md-only, and checked again in FastAPI.
  confirm_replace: z.boolean().optional(),
});

router.post("/awarded", tenderDeskOnly, validate(awardedTenderEntry), async (req, res, next) => {
  try {
    const data = await pyClient.post("/tender/awarded", {
      ...req.body,
      // Identity always from the verified session, never the body.
      acting_role: req.user!.role,
      actor: actorOf(req),
    });
    // An award changes the linked quotation's status too, so the
    // quotation caches must go as well — otherwise Past Quotations keeps
    // showing the old status for up to 30s.
    invalidate("tender:");
    invalidate("quotation:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// Awarded-edit bug, 2026-12-14 (Mani). desk2 OWNS this module but could
// not edit an entry after saving: there was no edit route at all, and
// POST /awarded refuses an existing entry unless the caller is md and
// passes confirm_replace.
//
// `tenderDeskOnly` is md + desk2, the same gate POST /awarded already
// uses and the same pair docs/permissions_matrix.json records as write
// on `awarded` - so this adds no new access, it closes a gap between the
// policy and what the code allowed. FastAPI gates it again through
// PortalStore.update()'s own require_write(), which is what writes the
// audit entry with old -> new values.
router.put("/awarded/:offerNo", tenderDeskOnly, validate(awardedTenderEntry), async (req, res, next) => {
  try {
    const data = await pyClient.put(`/tender/awarded/${encodeURIComponent(req.params.offerNo)}`, {
      ...req.body,
      // Identity always from the verified session, never the body.
      acting_role: req.user!.role,
      actor: actorOf(req),
    });
    // An edit does not change the linked quotation's status (FastAPI
    // deliberately does not re-push it), so only the tender caches go.
    invalidate("tender:");
    res.json(data);
  } catch (err: any) {
    unwrapPyError(err, res, next);
  }
});

// MASTER TASK v4, Phase 4 — Tender Parser. role/username always come
// from the verified JWT, never the request body.
router.post("/parse", tenderDeskOnly, upload.single("file"), async (req, res, next) => {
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

router.get("/drafts", tenderDeskOnly, async (req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/drafts", { role: req.user!.role, status: req.query.status }));
  } catch (err) {
    next(err);
  }
});

router.get("/drafts/:draftId", tenderDeskOnly, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/tender/drafts/${encodeURIComponent(req.params.draftId)}`, { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.post("/drafts/:draftId/approve", tenderDeskOnly, validate(savedTenderEntry), async (req, res, next) => {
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

router.post("/drafts/:draftId/reject", tenderDeskOnly, async (req, res, next) => {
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

router.get("/deadlines/upcoming", tenderDeskOnly, async (req, res, next) => {
  try {
    res.json(await pyClient.get("/tender/deadlines/upcoming", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

export default router;
