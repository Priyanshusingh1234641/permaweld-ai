import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

const contentSchema = z.object({ topic: z.string().min(1), num_slides: z.number().int().positive().optional() });

router.post("/generate-content", validate(contentSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/presentation/generate-content", req.body));
  } catch (err) {
    next(err);
  }
});

router.post("/build", async (req, res, next) => {
  try {
    const response = await pyClient.postBinary("/presentation/build", req.body);
    res.set("Content-Type", "application/vnd.openxmlformats-officedocument.presentationml.presentation");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    res.send(Buffer.from(response.data));
  } catch (err) {
    next(err);
  }
});

export default router;
