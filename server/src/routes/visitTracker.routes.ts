import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet, invalidate } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk1"));

router.get("", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("visits:all", 60 * 1000, () => pyClient.get("/visit-tracker"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/followups-due", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/visit-tracker/followups-due", { days: req.query.days }));
  } catch (err) {
    next(err);
  }
});

const visitSchema = z.object({
  visit_date: z.string().min(1),
  client_name: z.string().min(1),
  location: z.string().optional(),
  purpose: z.string().optional(),
  contact_person: z.string().optional(),
  discussion: z.string().optional(),
  outcome: z.string().optional(),
  next_followup_date: z.string().optional(),
  next_action: z.string().optional(),
  salesperson: z.string().optional(),
});

router.post("", validate(visitSchema), async (req, res, next) => {
  try {
    const data = await pyClient.post("/visit-tracker", req.body);
    invalidate("visits:");
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
