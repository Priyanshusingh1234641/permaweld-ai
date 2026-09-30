import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

const tenderWinSchema = z.object({
  client_name: z.string().min(1),
  tender_value: z.number().positive(),
  product_type: z.string().min(1),
  competition: z.string().optional(),
});

router.post("/tender-win", validate(tenderWinSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/predictions/tender-win", req.body));
  } catch (err) {
    next(err);
  }
});

const cashFlowSchema = z.object({ months_ahead: z.number().int().positive().optional() });

router.post("/cash-flow", validate(cashFlowSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/predictions/cash-flow", req.body));
  } catch (err) {
    next(err);
  }
});

const pricingSchema = z.object({
  client_name: z.string().min(1),
  service_type: z.string().min(1),
  scope_details: z.string().min(1),
  target_margin: z.number().positive().optional(),
});

router.post("/pricing", validate(pricingSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/predictions/pricing", req.body));
  } catch (err) {
    next(err);
  }
});

export default router;
