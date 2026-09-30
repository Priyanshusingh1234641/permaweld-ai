import FormData from "form-data";
import { Router } from "express";
import multer from "multer";
import { z } from "zod";
import { env } from "../config/env";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";
import axios from "axios";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md","desk1","desk2","desk3"));

const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 15 * 1024 * 1024 } });

router.post("/extract", upload.single("file"), async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ error: "No file uploaded" });

    const form = new FormData();
    form.append("file", req.file.buffer, { filename: req.file.originalname });

    const response = await axios.post(`${env.fastapiUrl}/doc-reader/extract`, form, {
      headers: { ...form.getHeaders(), "x-internal-secret": env.fastapiSharedSecret },
      timeout: 60000,
    });
    res.json(response.data);
  } catch (err) {
    next(err);
  }
});

const saveSchema = z.object({ data: z.record(z.string(), z.unknown()) });

router.post("/save-to-billing", validate(saveSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/doc-reader/save-to-billing", req.body));
  } catch (err) {
    next(err);
  }
});

router.post("/save-to-tender", validate(saveSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/doc-reader/save-to-tender", req.body));
  } catch (err) {
    next(err);
  }
});

export default router;
