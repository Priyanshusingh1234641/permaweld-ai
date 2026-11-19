import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

// RBAC audit fix (2026-11-19, Fix 1) — the Phase 10.1 reasoning above this
// comment (preserved in git history) was real for the OLD web/ app's
// DataEntry.tsx, which read `/api/stock/summary`'s `categories[x].total_bal`
// for every desk. That page no longer exists: next-app's own data-entry
// "Stock In" tab (the only one that ever called useStockSummary()) is
// gated to md/desk4 only (next-app/lib/domain/data-entry-tabs.ts's
// tabsForRole()) — confirmed by grep, no desk1/2/3 component calls
// useStockSummary() at all today. Re-audited live (2026-11-19): desk1 and
// desk2 were able to read this endpoint's real `total_value` (full
// inventory valuation, ~Rs 54L) with no legitimate caller needing it.
// Restricted to md/desk4 (the only roles with a real Stock Overview/Stock
// In need) to match actual usage, same as /dispatch-log below already was.
router.get("/summary", requireRole("md", "desk4"), async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("stock:summary", 60 * 1000, () => pyClient.get("/stock/summary"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

const productsQuery = z.object({ category: z.string().optional() });

// RBAC audit fix (2026-11-19, Fix 1) — /products never carried a value
// field (always just product names), so desk1/desk2's real, confirmed
// need here (Quotation/Tender/Invoice product pickers — see
// new-quotation-tab.tsx, new-tender-tab.tsx, new-invoice-tab.tsx) was
// never a valuation leak. It WAS, however, open to desk3, which has no
// product-picking page anywhere in next-app (confirmed by grep — no
// desk3-reachable component imports useStockProducts/getStockProducts).
// Restricted to the roles with a real caller. desk1/desk2 additionally
// get a quantity-only `availability` array (item/qty/unit, sourced from
// utils.stock_loader.get_product_availability() — never
// get_stock_summary()'s total_value or any other valuation figure) so
// they can check real stock levels while building a quote/tender, which
// the plain name list alone never allowed. `products` itself (the plain
// name list every picker dropdown already renders) is byte-identical
// across every role — zero frontend changes needed.
router.get("/products", requireRole("md", "desk1", "desk2", "desk4"), validate(productsQuery, "query"), async (req, res, next) => {
  try {
    const { category } = req.query as unknown as z.infer<typeof productsQuery>;
    const { value, hit } = await getOrSet(`stock:products:${category ?? "all"}`, 60 * 1000, () =>
      pyClient.get("/stock/products", { category })
    );
    if (req.user!.role === "desk1" || req.user!.role === "desk2") {
      const { value: availabilityResp } = await getOrSet(`stock:products-availability:${category ?? "all"}`, 60 * 1000, () =>
        pyClient.get<{ products: unknown; reportDate: string | null }>("/stock/products/availability", { category })
      );
      // `products` stays the plain name list from the call above (so
      // every existing picker dropdown keeps working byte-identically);
      // the quantity-only rows land under a distinct `availability` key,
      // never overwriting `products`.
      return res
        .set("X-Cache", hit ? "HIT" : "MISS")
        .json({ ...(value as object), availability: availabilityResp.products, reportDate: availabilityResp.reportDate });
    }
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
