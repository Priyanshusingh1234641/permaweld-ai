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

export default router;
