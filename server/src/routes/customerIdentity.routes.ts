import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 28 — Canonical Customer Identity. Same md-only gate as
// client.routes.ts / customerHistory.routes.ts / tallyConnect.routes.ts —
// no new role, no bypass. Thin proxy only; all real logic + a second,
// internal role check (defense in depth) live in FastAPI's
// agent_core/customer_identity/.

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/reviews/pending", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/customer-identity/reviews/pending"));
  } catch (err) {
    next(err);
  }
});

const resolveReviewSchema = z.object({
  decision: z.enum(["VERIFIED", "REJECTED"]),
  note: z.string().optional(),
  // Required only to resolve a CONFLICT review (two plausible candidates)
  // in favor of the non-default one; validator.py-equivalent enforcement
  // that it's one of the review's own two candidates happens server-side
  // in agent_core.customer_identity.review.resolve_review().
  target_canonical_customer_id: z.string().optional(),
});

router.post("/reviews/:reviewId/resolve", validate(resolveReviewSchema), async (req, res, next) => {
  try {
    // username/role come from the verified JWT (req.user), never from the
    // request body — a caller cannot claim a different role than the one
    // their own token carries.
    res.json(
      await pyClient.post(`/customer-identity/reviews/${encodeURIComponent(req.params.reviewId)}/resolve`, {
        ...req.body,
        username: req.user!.username,
        role: req.user!.role,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/360/:canonicalCustomerId", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/customer-identity/360/${encodeURIComponent(req.params.canonicalCustomerId)}`));
  } catch (err) {
    next(err);
  }
});

const resolveSchema = z.object({ source_system: z.string().min(1) });

router.post("/:name/resolve", validate(resolveSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/customer-identity/${encodeURIComponent(req.params.name)}/resolve`, req.body));
  } catch (err) {
    next(err);
  }
});

// Phase 33 — Real Customer Identity Population. `role` always comes from
// the verified JWT (req.user), never the request body — same principle
// reviews/:reviewId/resolve above already applies. Optional source_systems
// lets a caller scope a run (e.g. just "sales_data.xlsx"); omitted means
// every source agent_core.customer_identity.population.SOURCE_LOADERS knows.
const populateSchema = z.object({ source_systems: z.array(z.string()).optional() });

router.post("/populate/preview", validate(populateSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/customer-identity/populate/preview", { ...req.body, role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.post("/populate", validate(populateSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/customer-identity/populate", { ...req.body, role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.get("/:name", async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/customer-identity/${encodeURIComponent(req.params.name)}`));
  } catch (err) {
    next(err);
  }
});

export default router;
