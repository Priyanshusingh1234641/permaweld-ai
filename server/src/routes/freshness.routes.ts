import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

// Added 2026-12-04 (global period selector) — the one "Tally data as of"
// freshness signal every data page's shared badge calls, regardless of
// that page's own role gate. Deliberately a SEPARATE router from
// tally.routes.ts (md-only, the "Live Tally" page's own backend) — the
// badge needs to be visible on desk-facing pages too (sales is md+desk1,
// stock is md+desk1+desk2+desk4, etc.), which could never reach an
// md-only route. Proxies the SAME fastapi_service/routers/tally.py
// /freshness endpoint every role-specific router would otherwise have
// needed its own identical copy of.
const router = Router();
router.use(requireAuth);
router.use(requireRole("md", "desk1", "desk2", "desk3", "desk4"));

// Short TTL (matches the FastAPI side's own 60s) — this reflects "how
// long ago did the sync job run," not a slow-changing business figure,
// so it should never lag the real sync_cursors.json state by more than
// a minute or so.
router.get("/", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("tally:freshness", 60 * 1000, () => pyClient.get("/tally/freshness"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

export default router;
