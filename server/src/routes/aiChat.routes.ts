import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Phase 42 — Claude API reasoning + controlled tool-calling layer. Any
// authenticated role may reach this endpoint (requireAuth only, no
// requireRole here) — per-tool authorization is enforced server-side in
// agent_core/llm/tools.py (TOOL_ROLE_REQUIREMENTS), mirroring each
// underlying service's own existing role restriction, exactly like
// agent_core_test.py's _dispatch() already re-checks role per-agent. role/
// username always come from the verified JWT (req.user), never trusted
// from the request body.

const router = Router();
router.use(requireAuth);

// Phase 52 — `channel` is optional, defaults to "text" (byte-identical
// behavior to every pre-Phase-52 caller). See
// agent_core/llm/service.py::ask_business_question()'s own docstring —
// this never selects a different Claude client, tool set, or RBAC path,
// only a brevity instruction and a telemetry bucket.
//
// Phase 63 — `history` is optional (defaults to none, byte-identical
// behavior to every pre-Phase-63 caller), carrying the CALLER's own
// already-displayed prior turns of this same conversation — no new
// backend session store. Validated strictly here (role enum, bounded
// length/size) purely to reject a malformed/oversized request outright;
// the real, smaller truncation bound is applied server-side in
// agent_core/llm/service.py._sanitize_history(), the only place that
// matters for what actually reaches Claude.
// Phase 66 — `conversation_id` is optional (defaults to none, byte-
// identical behavior to every pre-Phase-66 caller), an opaque grouping
// key for the NEW persistent conversation-memory store only — it has no
// effect on `history` or the real-time Claude request. Bounded length
// purely to reject a malformed request outright.
//
// Phase 90 — `current_screen` is optional (defaults to none, byte-
// identical behavior to every pre-Phase-90 caller), the frontend's own
// already-normalized screen label (next-app/lib/screen-context.ts) for
// the page the user is currently viewing. Bounded length here purely to
// reject a malformed request outright — agent_core/llm/system_prompt.py
// is the real, authoritative gate (a strict route-shape regex), since
// this value is UNTRUSTED CONTEXT that must never become part of a
// system instruction, no matter what reaches this endpoint.
const chatSchema = z.object({
  message: z.string().trim().min(1).max(2000),
  channel: z.enum(["text", "voice"]).optional().default("text"),
  history: z
    .array(z.object({ role: z.enum(["user", "assistant"]), content: z.string().trim().min(1).max(4000) }))
    .max(40)
    .optional()
    .default([]),
  conversation_id: z.string().trim().min(1).max(200).optional(),
  current_screen: z.string().trim().min(1).max(200).optional(),
  // Generative JARVIS Voice — optional (defaults to none, byte-identical
  // behavior to every pre-existing caller), only ever meaningful when
  // channel is "voice" (agent_core/llm/system_prompt.py ignores it
  // otherwise). Already resolved to one concrete language by the frontend
  // before this request is sent — "auto" never reaches the backend as a
  // literal value. Bounded length purely to reject a malformed request
  // outright, same convention as current_screen above.
  voice_language: z.string().trim().min(1).max(20).optional(),
});

router.post("/chat", validate(chatSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/ai/chat", {
        message: req.body.message,
        channel: req.body.channel,
        history: req.body.history,
        conversation_id: req.body.conversation_id,
        current_screen: req.body.current_screen,
        voice_language: req.body.voice_language,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

// Voice Phase 2 (streaming) — same request shape/validation as POST /chat
// above (reuses chatSchema as-is; `channel` is accepted but ignored, see
// AiChatStreamRequest's own docstring in ai_chat.py — this endpoint is
// voice-only by construction), but pipes FastAPI's SSE response straight
// through to the browser as bytes arrive instead of buffering the whole
// body first — the entire point of streaming. Used ONLY by the voice
// pipeline (hooks/use-voice-commands.ts); the existing POST /chat above
// stays completely untouched for the text panel and every other caller.
router.post("/chat/stream", validate(chatSchema), async (req, res, next) => {
  try {
    const upstream = await pyClient.postStream("/ai/chat/stream", {
      message: req.body.message,
      history: req.body.history,
      conversation_id: req.body.conversation_id,
      current_screen: req.body.current_screen,
      voice_language: req.body.voice_language,
      role: req.user!.role,
      username: req.user!.username,
    });
    res.setHeader("Content-Type", "text/event-stream");
    res.setHeader("Cache-Control", "no-cache, no-transform");
    res.setHeader("Connection", "keep-alive");
    res.flushHeaders();
    upstream.data.on("error", (err: Error) => {
      // The upstream FastAPI stream itself never raises mid-stream (see
      // ask_business_question_stream()'s own docstring) — this covers a
      // genuine transport-level failure (FastAPI process dying mid-
      // response, a dropped connection) after headers were already sent,
      // where next(err)'s normal JSON error handler can no longer apply
      // (the response has already started as text/event-stream).
      // Ending the response is the best available recovery; the
      // frontend's own stream reader treats an unexpectedly-closed
      // connection as "no 'done' event arrived" and falls back
      // accordingly (same degradation path as a request that never
      // reached the server at all).
      res.end();
    });
    req.on("close", () => {
      // The client (tab closed, navigated away, barge-in abort) hung up
      // before the stream finished — stop reading from FastAPI rather
      // than leaving that upstream request to run to completion for
      // nobody. destroy() on an axios "stream" responseType's Readable
      // aborts the underlying HTTP request.
      upstream.data.destroy();
    });
    upstream.data.pipe(res);
  } catch (err) {
    next(err);
  }
});

// Phase 44 — lightweight aggregate operational telemetry (counts/
// durations/statuses only, never a prompt or answer). md-only, matching
// every other intelligence-adjacent endpoint.
router.get("/telemetry", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/telemetry", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// Owner request, 2026-11-25 — PII-masking admin debug view: the last 20
// requests' actual outgoing payload, exactly as masked. Same real-auth
// pattern as /telemetry above (requireRole("md") here is the actual
// enforcement; the role=md FastAPI receives is Express already having
// verified it, not a second independent check).
router.get("/debug-log", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/debug-log", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

const feedbackSchema = z.object({
  question: z.string().trim().min(1).max(2000),
  tools_used: z.array(z.string()).default([]),
  grounded_answer_status: z.string().min(1),
  accepted: z.boolean(),
  issue_category: z.string().optional(),
  explanation: z.string().max(2000).optional(),
  // Phase 48 Sections 2/19 — optional, carried straight through from the
  // client's own AiChatResult; request_id makes submission idempotent.
  request_id: z.string().optional(),
  latency_ms: z.number().optional(),
  tool_call_count: z.number().optional(),
  input_tokens: z.number().optional(),
  output_tokens: z.number().optional(),
  // MASTER TASK v3, Item 9 (2026-11-10) — the 👍/👎 widget's own fields.
  answer: z.string().max(4000).optional(),
  data_as_of: z.string().nullable().optional(),
});

// Phase 46 Section 5 — lightweight operational user-acceptance feedback
// for one AI chat interaction. Any authenticated role may submit
// feedback on their own interaction (requireAuth only, same open-access
// convention /chat already uses); role/username always come from the
// verified JWT, never trusted from the request body.
router.post("/feedback", validate(feedbackSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/ai/chat/feedback", {
        ...req.body,
        role: req.user!.role,
        username: req.user!.username,
        // Multi-person accounts — the PERSON who submitted this (falls
        // back to the account's own shared name for a 0-person account).
        person_name: req.user!.name,
      })
    );
  } catch (err) {
    next(err);
  }
});

// md-only aggregate summary — never raw question/explanation text in
// bulk, matching /telemetry's own convention.
router.get("/feedback/summary", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/feedback/summary", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v3, Item 9 (2026-11-10) — md-only review list: the real
// individual records, newest first, for a human reviewer to read.
router.get("/feedback/list", requireRole("md"), async (req, res, next) => {
  try {
    const limit = typeof req.query.limit === "string" ? Number(req.query.limit) : undefined;
    res.json(await pyClient.get("/ai/chat/feedback/list", { role: "md", limit }));
  } catch (err) {
    next(err);
  }
});

const insufficientDataReviewSchema = z.object({ verdict: z.string().min(1) });

// Phase 48 Section 8 — md-only (an MD reviewer's judgment call).
router.post(
  "/feedback/:feedbackId/insufficient-data-review",
  requireRole("md"),
  validate(insufficientDataReviewSchema),
  async (req, res, next) => {
    try {
      res.json(
        await pyClient.post(`/ai/chat/feedback/${encodeURIComponent(req.params.feedbackId)}/insufficient-data-review`, {
          verdict: req.body.verdict,
          role: req.user!.role,
          username: req.user!.username,
        })
      );
    } catch (err) {
      next(err);
    }
  }
);

// Phase 48 Section 10 — the lightweight AI quality summary, md-only.
router.get("/quality/summary", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/quality/summary", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// Phase 48 Section 10/11 — the improvement-candidate registry, md-only.
router.get("/quality/candidates", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/quality/candidates", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// Phase 48 Section 11 — (re)generate candidates from current evidence,
// md-only. Never applies anything.
router.post("/quality/candidates/generate", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.post("/ai/chat/quality/candidates/generate", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// Phase 51 Section 17 — required only when new_status is DEPLOYED (see
// agent_core.llm.improvement_candidates.transition()'s own validation);
// optional here so every earlier, non-DEPLOYED transition keeps working.
const transitionSchema = z.object({
  new_status: z.string().min(1),
  version_info: z
    .object({
      version_id: z.string().min(1),
      previous_version: z.string().nullable().optional(),
      change_reason: z.string().min(1),
      evaluation_results: z.record(z.any()).optional(),
    })
    .optional(),
});

// Phase 48 Section 13 — the ONLY way a candidate's lifecycle status
// changes, md-only. Phase 51 Section 17 — a transition to DEPLOYED also
// represents a rollback (redeploy with fresh version_info).
router.post(
  "/quality/candidates/:candidateId/transition",
  requireRole("md"),
  validate(transitionSchema),
  async (req, res, next) => {
    try {
      res.json(
        await pyClient.post(`/ai/chat/quality/candidates/${encodeURIComponent(req.params.candidateId)}/transition`, {
          new_status: req.body.new_status,
          version_info: req.body.version_info,
          role: req.user!.role,
          username: req.user!.username,
        })
      );
    } catch (err) {
      next(err);
    }
  }
);

const attachTestSchema = z.object({
  test_question: z.string().min(1).max(2000),
  before_behavior: z.string().min(1).max(2000),
  after_behavior: z.string().min(1).max(2000),
  verdict: z.string().min(1),
  synthetic: z.boolean().default(true),
});

// Phase 48 Section 12 — attach one BEFORE/AFTER test record, md-only.
router.post(
  "/quality/candidates/:candidateId/test",
  requireRole("md"),
  validate(attachTestSchema),
  async (req, res, next) => {
    try {
      res.json(
        await pyClient.post(`/ai/chat/quality/candidates/${encodeURIComponent(req.params.candidateId)}/test`, {
          ...req.body,
          role: req.user!.role,
          username: req.user!.username,
        })
      );
    } catch (err) {
      next(err);
    }
  }
);

const recordOutcomeSchema = z.object({
  outcome_status: z.string().min(1),
  note: z.string().min(5).max(2000),
});

// Phase 51 Section 4/5 — the ONLY way a real human-recorded business
// outcome for an AI interaction is captured, md-only. A real explanation
// is required (see agent_core.llm.outcomes.OutcomeStore.record_manual_outcome).
router.post(
  "/outcomes/:feedbackId",
  requireRole("md"),
  validate(recordOutcomeSchema),
  async (req, res, next) => {
    try {
      res.json(
        await pyClient.post(`/ai/chat/outcomes/${encodeURIComponent(req.params.feedbackId)}`, {
          outcome_status: req.body.outcome_status,
          note: req.body.note,
          role: req.user!.role,
          username: req.user!.username,
        })
      );
    } catch (err) {
      next(err);
    }
  }
);

router.get("/outcomes/:feedbackId", requireRole("md"), async (req, res, next) => {
  try {
    res.json(
      await pyClient.get(`/ai/chat/outcomes/${encodeURIComponent(req.params.feedbackId)}`, { role: "md" })
    );
  } catch (err) {
    next(err);
  }
});

// Phase 51 Sections 8-10, 20 — honest READY/NOT_READY dataset assessment,
// md-only.
router.get("/dataset/readiness", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/dataset/readiness", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// Phase 51 Section 7 — minimum-metadata learning dataset export, md-only.
router.get("/dataset/export", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/dataset/export", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

// Phase 51 Section 19 — lightweight current-vs-previous period quality
// trend, md-only. Never claims a direction from a tiny sample.
router.get("/quality/trend", requireRole("md"), async (_req, res, next) => {
  try {
    res.json(await pyClient.get("/ai/chat/quality/trend", { role: "md" }));
  } catch (err) {
    next(err);
  }
});

export default router;
