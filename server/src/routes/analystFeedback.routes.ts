/**
 * Data Analyst AI feedback API — MASTER TASK v3, Part 3.
 * READ/WRITE proxy to fastapi_service/routers/analyst_feedback.py.
 *
 * requireRole("md") — same gate as query_metric itself
 * (agent_core/llm/tools.py's own TOOL_ROLE_REQUIREMENTS).
 */
import { NextFunction, Request, Response, Router } from "express";
import { requireAuth, requireRole } from "../middleware/auth";
import { pyClient } from "../services/pyClient";

const router = Router();
router.use(requireAuth);
router.use(requireRole("md"));

function forwardFastApiError(err: any, res: Response, next: NextFunction) {
  if (err?.response?.status && err.response.data !== undefined) {
    return res.status(err.response.status).json(err.response.data);
  }
  next(err);
}

router.get("/", async (req, res, next) => {
  try {
    const limit = req.query.limit ? Number(req.query.limit) : undefined;
    const data = await pyClient.get("/analyst-feedback", {
      role: req.user!.role,
      ...(limit !== undefined ? { limit } : {}),
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

router.post("/", async (req, res, next) => {
  try {
    const { question, rating, tool_name, tool_args, comment } = req.body ?? {};
    const data = await pyClient.post("/analyst-feedback", {
      role: req.user!.role,
      username: req.user!.username,
      // Multi-person accounts — the PERSON who submitted this (falls back
      // to the account's own shared name for a 0-person account).
      person_name: req.user!.name,
      question,
      rating,
      tool_name,
      tool_args,
      comment,
    });
    res.json(data);
  } catch (err) {
    forwardFastApiError(err, res, next);
  }
});

export default router;
