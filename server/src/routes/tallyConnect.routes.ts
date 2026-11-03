import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { getOrSet } from "../services/cache";
import { pyClient } from "../services/pyClient";
import { getTallyIngestionSchedulerStatus } from "../services/tallyIngestionScheduler";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

router.get("/status", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/tally-connect/status"));
  } catch (err) {
    next(err);
  }
});

const configSchema = z.object({ host: z.string().min(1), port: z.number().int().optional() });

router.post("/config", validate(configSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/tally-connect/config", req.body));
  } catch (err) {
    next(err);
  }
});

router.get("/fetch/:type", async (req, res, next) => {
  try {
    const allowed = ["sales", "purchases", "stock", "outstanding"];
    if (!allowed.includes(req.params.type)) return res.status(400).json({ error: "Invalid fetch type" });
    res.json(await pyClient.get(`/tally-connect/fetch/${req.params.type}`, req.query as Record<string, unknown>));
  } catch (err) {
    next(err);
  }
});

router.post("/sync-all", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/tally-connect/sync-all", req.body));
  } catch (err) {
    next(err);
  }
});

// Phase 27 — Automated Append-Only Tally Ingestion. Separate from /sync-all
// (which is used live by the AI Chat "Connect Live to Tally" feature and is
// left completely unmodified) — this triggers one historical-ingestion run
// against the new, isolated agent_core.tally_history store and returns only
// statistics (never raw Tally rows). Reuses this router's existing
// requireAuth + requireRole("md") gate — no new role, no bypass.
const ingestHistoricalSchema = z.object({
  from_date: z.string().min(1).optional(),
  to_date: z.string().min(1).optional(),
  // MASTER TASK v3, Part 2 — lets an MD explicitly request the real full
  // historical resync (bypassing the incremental cursor) from this same
  // manual endpoint, instead of needing a separate route.
  force_full: z.boolean().optional(),
});

// MASTER TASK v3, Part 2 — same reasoning as tallyIngestionScheduler.ts's
// own INGESTION_TIMEOUT_MS: this endpoint now runs the combined summary +
// previously-unwired detail ingestion in one FastAPI call, real work the
// shared 60s pyClient default was never sized for.
const INGEST_HISTORICAL_TIMEOUT_MS = 180_000;

router.post("/ingest-historical", validate(ingestHistoricalSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/tally-connect/ingest-historical", req.body, INGEST_HISTORICAL_TIMEOUT_MS));
  } catch (err) {
    next(err);
  }
});

router.get("/ingestion-status", (_req, res) => {
  res.json(getTallyIngestionSchedulerStatus());
});

// Tally AI Agent — real, deterministic Tally-scoped intelligence. Same
// md-only gate as every other route in this router; role for the NL query
// always comes from the verified JWT, never the request body.

router.get("/data-quality", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/tally-connect/data-quality"));
  } catch (err) {
    next(err);
  }
});

router.get("/business-summary", async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/tally-connect/business-summary"));
  } catch (err) {
    next(err);
  }
});

const tallyQuerySchema = z.object({
  question: z.string().trim().min(1).max(500),
  canonical_customer_id: z.string().optional(),
});

router.post("/query", validate(tallyQuerySchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/tally-connect/query", {
        role: req.user!.role,
        question: req.body.question,
        canonical_customer_id: req.body.canonical_customer_id,
      })
    );
  } catch (err) {
    next(err);
  }
});

export default router;
