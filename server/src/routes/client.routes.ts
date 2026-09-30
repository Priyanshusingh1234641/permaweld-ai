import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/list", async (_req, res, next) => {
  try {
    const { value, hit } = await getOrSet("client:list", 5 * 60 * 1000, () => pyClient.get("/client/list"));
    res.set("X-Cache", hit ? "HIT" : "MISS").json(value);
  } catch (err) {
    next(err);
  }
});

router.get("/:name", async (req, res, next) => {
  try {
    const data = await pyClient.get(`/client/${encodeURIComponent(req.params.name)}`);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

export default router;
