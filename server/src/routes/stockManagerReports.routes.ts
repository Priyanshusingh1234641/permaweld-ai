import FormData from "form-data";
import { Router } from "express";
import multer from "multer";
import axios from "axios";
import { env } from "../config/env";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

// Stock Manager daily Excel report ingestion — MASTER TASK v3, Stock
// Manager Excel ingestion STEP 2. Upload is desk4/md-only, the SAME
// STOCK_ROLES convention stock.routes.ts already uses for the dispatch
// ledger; reads (/latest, /dispatch) stay open to every authenticated
// desk, matching /stock/summary's own "every desk needs current stock"
// precedent — many surfaces besides the upload page (dashboard, /stock,
// Smart Stock, JARVIS, alerts) read the latest report.
const router = Router();
router.use(requireAuth);

const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 15 * 1024 * 1024 } });

router.post("/upload", requireRole("md", "desk4"), upload.single("file"), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: "No file uploaded" });

    const form = new FormData();
    form.append("file", req.file.buffer, { filename: req.file.originalname });
    form.append("uploaded_by", req.user!.username);

    // A rejected format (StockManagerFormatError) surfaces as FastAPI's own
    // 400 with a specific, human-readable detail — errorHandler.ts already
    // forwards any real 4xx from a pyClient/axios call verbatim, so the
    // desk4/md user sees exactly why their upload was rejected without any
    // bespoke handling needed here (same as docReader.routes.ts's /extract).
    const response = await axios.post(`${env.fastapiUrl}/stock-manager-reports/upload`, form, {
      headers: { ...form.getHeaders(), "x-internal-secret": env.fastapiSharedSecret },
      timeout: 60000,
    });
    res.json(response.data);
  } catch (err) {
    next(err);
  }
});

router.get("/latest", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/stock-manager-reports/latest"));
  } catch (err) {
    next(err);
  }
});

router.get("/dispatch", async (req, res, next) => {
  try {
    const needsReview = typeof req.query.needs_review === "string" ? req.query.needs_review : undefined;
    res.json(await pyClient.get("/stock-manager-reports/dispatch", needsReview ? { needs_review: needsReview } : undefined));
  } catch (err) {
    next(err);
  }
});

export default router;
