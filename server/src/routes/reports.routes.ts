import { Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

async function servePdf(res: import("express").Response, next: import("express").NextFunction, path: string, params?: Record<string, unknown>) {
  try {
    const response = await pyClient.getBinary(path, params);
    res.set("Content-Type", "application/pdf");
    res.set("Content-Disposition", response.headers["content-disposition"]);
    res.send(Buffer.from(response.data));
  } catch (err) {
    next(err);
  }
}

router.get("/full", (_req, res, next) => servePdf(res, next, "/reports/full"));
router.get("/client/:name", (req, res, next) => servePdf(res, next, `/reports/client/${encodeURIComponent(req.params.name)}`));
router.get("/monthly", (req, res, next) => servePdf(res, next, "/reports/monthly", { month: req.query.month, year: req.query.year }));
router.get("/stock", (_req, res, next) => servePdf(res, next, "/reports/stock"));
router.get("/dispatch", (_req, res, next) => servePdf(res, next, "/reports/dispatch"));
router.get("/billing", (_req, res, next) => servePdf(res, next, "/reports/billing"));

export default router;
