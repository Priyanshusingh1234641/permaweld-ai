/**
 * AI Memory, Consent, Preferences & Learning Foundation API — Phase 66.
 * Proxies straight to fastapi_service/routers/memory.py.
 *
 * Every per-user route (consent, conversation memory, preferences) forwards
 * `username` from the verified JWT (req.user!.username), NEVER from the
 * request body — this is the actual per-user isolation enforcement: a
 * caller cannot name a different username to read/change, because the
 * username used is always the one already authenticated, not supplied.
 * Learning-foundation routes (example-proposal review, dataset snapshots,
 * model versions) also forward role the same way, matching every other
 * MD-only route in this codebase.
 */
import { NextFunction, Request, Response, Router } from "express";
import { z } from "zod";
import { requireAuth } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

// ---------------------------------------------------------------------------
// Consent
// ---------------------------------------------------------------------------
router.get("/consent", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/consent", { username: req.user!.username }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const setConsentSchema = z.object({
  text_memory_enabled: z.boolean().optional(),
  voice_history_enabled: z.boolean().optional(),
  retention_days: z.number().int().positive().optional(),
});

router.post("/consent", validate(setConsentSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/memory/consent/set", {
        ...req.body,
        username: req.user!.username,
      })
    );
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// ---------------------------------------------------------------------------
// Conversation memory
// ---------------------------------------------------------------------------
router.get("/conversation", async (req, res, next) => {
  try {
    const query = typeof req.query.query === "string" ? req.query.query : undefined;
    const limit = typeof req.query.limit === "string" ? Number(req.query.limit) : undefined;
    res.json(await pyClient.post("/memory/conversation", { username: req.user!.username, query, limit }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const deleteConversationSchema = z.object({ conversation_id: z.string().trim().min(1).max(200) });

router.post("/conversation/delete", validate(deleteConversationSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/conversation/delete", { username: req.user!.username, conversation_id: req.body.conversation_id }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/conversation/delete-all", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/conversation/delete-all", { username: req.user!.username }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// ---------------------------------------------------------------------------
// Preferences
// ---------------------------------------------------------------------------
router.get("/preferences", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/preferences", { username: req.user!.username }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const setPreferenceSchema = z.object({
  key: z.string().trim().min(1).max(100),
  value: z.string().trim().min(1).max(1000),
});

router.post("/preferences", validate(setPreferenceSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/preferences/set", { ...req.body, username: req.user!.username }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const deletePreferenceSchema = z.object({ key: z.string().trim().min(1).max(100) });

router.post("/preferences/delete", validate(deletePreferenceSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/preferences/delete", { username: req.user!.username, key: req.body.key }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/preferences/delete-all", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/preferences/delete-all", { username: req.user!.username }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

// ---------------------------------------------------------------------------
// Learning foundation — MD-only for review/listing; propose is self-service
// (any authenticated user may propose their OWN interaction).
// ---------------------------------------------------------------------------
const proposeExampleSchema = z.object({
  source: z.enum(["ai_feedback", "conversation_memory"]),
  source_record_id: z.string().trim().min(1).max(200),
});

router.post("/learning/example-proposals/propose", validate(proposeExampleSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/learning/example-proposals/propose", { ...req.body, username: req.user!.username }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/learning/example-proposals", async (req, res, next) => {
  try {
    const status = typeof req.query.status === "string" ? req.query.status : undefined;
    res.json(await pyClient.post("/memory/learning/example-proposals/list", { role: req.user!.role, status }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

const reviewNoteSchema = z.object({ note: z.string().trim().max(1000).optional() });

router.post("/learning/example-proposals/:proposalId/approve", validate(reviewNoteSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/memory/learning/example-proposals/${encodeURIComponent(req.params.proposalId)}/approve`, {
        role: req.user!.role,
        username: req.user!.username,
        note: req.body.note,
      })
    );
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/learning/example-proposals/:proposalId/reject", validate(reviewNoteSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/memory/learning/example-proposals/${encodeURIComponent(req.params.proposalId)}/reject`, {
        role: req.user!.role,
        username: req.user!.username,
        note: req.body.note,
      })
    );
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/learning/example-proposals/:proposalId/source", async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/memory/learning/example-proposals/${encodeURIComponent(req.params.proposalId)}/source`, {
        role: req.user!.role,
      })
    );
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/learning/example-proposals/:proposalId/delete", async (req, res, next) => {
  try {
    res.json(
      await pyClient.post(`/memory/learning/example-proposals/${encodeURIComponent(req.params.proposalId)}/delete`, {
        role: req.user!.role,
      })
    );
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/learning/dataset-snapshots", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/learning/dataset-snapshots/create", { role: req.user!.role }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/learning/dataset-snapshots", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/learning/dataset-snapshots/list", { role: req.user!.role }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.get("/learning/model-versions", async (req, res, next) => {
  try {
    res.json(await pyClient.post("/memory/learning/model-versions/list", { role: req.user!.role }));
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
