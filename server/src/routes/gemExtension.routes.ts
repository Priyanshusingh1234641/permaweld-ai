import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension backend.
//
// GET /keywords is deliberately NOT behind requireAuth — content.js (a
// content script with no simple login session) fetches it at scan
// time, same as the FastAPI layer's own public GET. Every write
// (keyword edits, lead capture) is auth-gated below.
const router = Router();

router.get("/keywords", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/gem-extension/keywords"));
  } catch (err) {
    next(err);
  }
});

router.use(requireAuth);

const addKeywordSchema = z.object({ keyword: z.string().trim().min(1).max(100) });

router.post("/keywords", requireRole("md"), validate(addKeywordSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/gem-extension/keywords", { role: req.user!.role, username: req.user!.username, keyword: req.body.keyword }));
  } catch (err) {
    next(err);
  }
});

router.delete("/keywords/:keyword", requireRole("md"), async (req, res, next) => {
  try {
    res.json(
      await pyClient.delete(`/gem-extension/keywords/${encodeURIComponent(req.params.keyword)}?role=${encodeURIComponent(req.user!.role)}`)
    );
  } catch (err) {
    next(err);
  }
});

const confirmKeywordSchema = z.object({ confirmed: z.boolean().optional().default(true) });

router.post("/keywords/:keyword/confirm", requireRole("md"), validate(confirmKeywordSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/gem-extension/keywords/${encodeURIComponent(req.params.keyword)}/confirm`, {
        role: req.user!.role,
        confirmed: req.body.confirmed,
      })
    );
  } catch (err) {
    next(err);
  }
});

const addLeadSchema = z.object({
  offer_no: z.string().trim().min(1),
  client_name: z.string().trim().min(1),
  items_summary: z.string().optional().default(""),
  link: z.string().optional(),
  category: z.string().optional(),
  validity: z.string().optional(),
});

router.post("/leads", requireRole("md", "desk2"), validate(addLeadSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/gem-extension/leads", {
        role: req.user!.role,
        username: req.user!.username,
        offer_no: req.body.offer_no,
        client_name: req.body.client_name,
        items_summary: req.body.items_summary,
        link: req.body.link,
        category: req.body.category,
        validity: req.body.validity,
      })
    );
  } catch (err) {
    next(err);
  }
});

router.get("/leads", requireRole("md", "desk2"), async (req, res, next) => {
  try {
    res.json(await pyClient.get("/gem-extension/leads", { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

router.post("/leads/:leadId/mark-reviewed", requireRole("md", "desk2"), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gem-extension/leads/${encodeURIComponent(req.params.leadId)}/mark-reviewed`, { role: req.user!.role }));
  } catch (err) {
    next(err);
  }
});

export default router;
