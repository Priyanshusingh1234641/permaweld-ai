import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

// Product catalog/summary reads are open to every desk — Quotation and
// Invoices (desk1/desk2) need the same product list + auto-price lookups
// that login_dashboard.py's get_product_list()/get_product_details() gave
// every page unrestricted. Only the write action below is desk4/md-only.
//
// Phase 10.1 re-verified this is a genuine, currently-real cross-desk need
// for /summary specifically (not just /products): web/src/pages/
// DataEntry.tsx (open to every desk — no requireRole beyond requireAuth on
// dataEntry.routes.ts) reads `/api/stock/summary`'s `categories[x].total_bal`
// field directly, to show current per-category stock balances while a desk
// user is entering data. Restricting this endpoint would break that real,
// working page for desk1/desk2/desk3 — left open deliberately, confirmed
// by evidence, not by unreviewed assumption. See PHASE10_1_SECURITY_FIX_REPORT.md.
router.get("/summary", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("stock:summary", 60 * 1000, () => pyClient.get("/stock/summary"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const productsQuery = z.object({ category: z.string().optional() });

router.get("/products", validate(productsQuery, "query"), async (req, res, next) => {
  try {
    const { category } = req.query as unknown as z.infer<typeof productsQuery>;
    const { value, hit } = await getOrSet(`stock:products:${category ?? "all"}`, 60 * 1000, () =>
      pyClient.get("/stock/products", { category })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/products/:name", async (req, res, next) => {
  try {
    const data = await pyClient.get(`/stock/products/${encodeURIComponent(req.params.name)}`);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

// Phase 10.1 correction: this route was originally wired through with the
// same "open to every desk" reasoning as /summary and /products above, but
// that assumption was never actually verified against a real caller. A
// Phase 10.1 endpoint-by-endpoint audit found: (a) `web/` has zero callers
// of this path at all, and (b) next-app's only caller
// (app/(dashboard)/stock-movement/page.tsx) already gates itself with
// `RequireRole allow={STOCK_ROLES}` — i.e. every real consumer of this
// detailed per-event dispatch data is already md/desk4-only. Unlike
// /summary (confirmed below to have a real, legitimate desk1-4 caller via
// web/'s DataEntry.tsx), this endpoint had no such cross-desk need — its
// backend-open state was a frontend-only enforcement gap, not a deliberate
// design choice, so it is restricted here to match its real usage exactly.
router.get("/dispatch-log", requireRole("md", "desk4"), async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("stock:dispatch-log", 60 * 1000, () => pyClient.get("/stock/dispatch-log"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const dispatchBody = z.object({
  product_name: z.string().min(1),
  quantity: z.number(),
  reference: z.string().optional().default(""),
});

router.post("/dispatch", requireRole("md", "desk4"), validate(dispatchBody), async (req, res, next) => {
  try {
    const data = await pyClient.post("/stock/dispatch", req.body);
    invalidate("stock:"); // Express-side cache — only stock entries, never a global clear
    res.json(data);
  } catch (err) {
    next(err);
  }
});

// Confirmed Dispatch Stock Ledger (Stock Quantity Update, Phase 3/4) — same
// STOCK_ROLES (md/desk4) convention as /dispatch above. This is where the
// actor's identity is actually established; FastAPI trusts it exactly the
// way it already trusts agentCoreApprovals.routes.ts's forwarded identity.
const requireStockWrite = requireRole("md", "desk4");

router.post("/dispatch-ledger/opening-snapshot", requireStockWrite, async (req, res, next) => {
  try {
    const data = await pyClient.post("/stock/dispatch-ledger/opening-snapshot", {
      actor_username: req.user!.username,
      actor_role: req.user!.role,
    });
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/dispatch-ledger/opening-snapshot", requireStockWrite, async (_req, res, next) => {
  try {
    const data = await pyClient.get("/stock/dispatch-ledger/opening-snapshot");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

const ledgerListQuery = z.object({ status: z.string().optional() });

router.get("/dispatch-ledger", requireStockWrite, validate(ledgerListQuery, "query"), async (req, res, next) => {
  try {
    const { status } = req.query as unknown as z.infer<typeof ledgerListQuery>;
    const data = await pyClient.get("/stock/dispatch-ledger", status ? { status } : undefined);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/dispatch-ledger/:id/calculated-stock", requireStockWrite, async (req, res, next) => {
  try {
    const data = await pyClient.get(`/stock/dispatch-ledger/${encodeURIComponent(req.params.id)}/calculated-stock`);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.post("/dispatch-ledger/:id/confirm", requireStockWrite, async (req, res, next) => {
  try {
    const data = await pyClient.post(`/stock/dispatch-ledger/${encodeURIComponent(req.params.id)}/confirm`, {
      actor_username: req.user!.username,
      actor_role: req.user!.role,
    });
    invalidate("stock:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/dispatch-quarantine", requireStockWrite, async (_req, res, next) => {
  try {
    const data = await pyClient.get("/stock/dispatch-quarantine");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get("/dispatch-log-raw", requireStockWrite, async (_req, res, next) => {
  try {
    const data = await pyClient.get("/stock/dispatch-log-raw");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
