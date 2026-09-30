import { Router } from "express";
import { requireAuth } from "../middleware/auth";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

// Smart Features Phase 8 Part 1 — this response now varies by role (see
// fastapi_service/routers/alerts.py's _filter_alerts_for_role), so the
// cache key MUST be role-scoped too — an un-scoped cache would otherwise
// serve one role's filtered response to a different role for up to the
// 2-minute TTL, silently reopening the exact cross-desk leak this fix
// closes. `role` comes from the verified JWT, never the request.
router.get("", async (req, res, next) => {
  try {
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`alerts:all:${role}`, 2 * 60 * 1000, () => pyClient.get("/alerts", { role }));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/notifications", async (req, res, next) => {
  try {
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`alerts:notifications:${role}`, 20 * 1000, () =>
      pyClient.get("/alerts/notifications", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/notifications/unread-count", async (req, res, next) => {
  try {
    const role = req.user!.role;
    const { value, hit } = await getOrSet(`alerts:notifications:count:${role}`, 20 * 1000, () =>
      pyClient.get("/alerts/notifications/unread-count", { role })
    );
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.post("/notifications/:id/read", async (req, res, next) => {
  try {
    const role = req.user!.role;
    const data = await pyClient.post(`/alerts/notifications/${encodeURIComponent(req.params.id)}/read?role=${encodeURIComponent(role)}`);
    invalidate("alerts:notifications:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
