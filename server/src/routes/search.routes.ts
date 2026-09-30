import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk1","desk2","desk3"));

const searchBody = z.object({
  query: z.string().min(1),
  history: z.array(z.object({ role: z.string(), text: z.string() })).default([]),
});

router.post("/", validate(searchBody), async (req, res, next) => {
  try {
    const data = await pyClient.post("/search", req.body);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
