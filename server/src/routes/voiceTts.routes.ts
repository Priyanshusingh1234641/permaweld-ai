import { Router } from "express";
import { z } from "zod";
import { requireAuth } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

// Voice Phase 3 (master task Part 6) — Sarvam text-to-speech passthrough.
// Any authenticated role may call this (matching ai_chat.py's own gate —
// TTS is not business-data-sensitive the way a tool call is); role/
// username always come from the verified JWT (req.user), never trusted
// from the request body.

const router = Router();
router.use(requireAuth);

const ttsSchema = z.object({
  text: z.string().trim().min(1).max(2500),
  language_code: z.enum(["en-IN", "hi-IN"]).optional().default("en-IN"),
  speaker: z.string().trim().min(1).max(50).optional(),
  pace: z.number().min(0.1).max(5).optional(),
});

// MASTER TASK v2, item 11 — "make Sarvam the default engine when
// SARVAM_API_KEY is set." Any authenticated role may check this (same
// gate as every other route in this file) — it reveals only a boolean,
// never the key.
router.get("/tts/status", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/voice/tts/status"));
  } catch (err) {
    next(err);
  }
});

// Sarvam credit state for the dashboard banner (owner request,
// 2026-12-14 — voice must not stop silently). Same gate and same
// reasoning as /tts/status above: a credit state and an estimate of our
// own spend, never the key and never any spoken text.
router.get("/tts/credits", async (req, res, next) => {
  try {
    res.json(await pyClient.get("/voice/tts/credits"));
  } catch (err) {
    next(err);
  }
});

router.post("/tts", validate(ttsSchema), async (req, res, next) => {
  try {
    res.json(
      await pyClient.post("/voice/tts", {
        text: req.body.text,
        language_code: req.body.language_code,
        speaker: req.body.speaker,
        pace: req.body.pace,
        role: req.user!.role,
        username: req.user!.username,
      })
    );
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v2, item 9 — the TRUE Sarvam streaming endpoint, piped
// straight through to the browser as bytes arrive, same real-streaming
// pattern aiChat.routes.ts's own POST /chat/stream already established
// (pyClient.postStream + upstream.data.pipe(res)) — just audio/mpeg
// instead of text/event-stream. FastAPI's own /voice/tts/stream still
// degrades every pre-flight failure (no key, rate limited, daily cap) to
// a 200 JSON {"unavailable": true, ...} body, same shape POST /tts
// already returns — this route passes that straight through too (the
// upstream Content-Type decides whether the frontend gets JSON or a real
// audio/mpeg stream, so no special-casing is needed here).
router.post("/tts/stream", validate(ttsSchema), async (req, res, next) => {
  try {
    const upstream = await pyClient.postStream("/voice/tts/stream", {
      text: req.body.text,
      language_code: req.body.language_code,
      speaker: req.body.speaker,
      pace: req.body.pace,
      role: req.user!.role,
      username: req.user!.username,
    });
    const upstreamContentType = String(upstream.headers["content-type"] ?? "application/octet-stream");
    res.setHeader("Content-Type", upstreamContentType);
    res.setHeader("Cache-Control", "no-cache, no-transform");
    upstream.data.on("error", (err: Error) => {
      // Same reasoning as /chat/stream's identical handler — a genuine
      // transport failure after headers (and possibly some audio bytes)
      // already went out can no longer go through next(err)'s normal
      // JSON error path.
      res.end();
    });
    req.on("close", () => {
      upstream.data.destroy();
    });
    upstream.data.pipe(res);
  } catch (err) {
    next(err);
  }
});

export default router;
