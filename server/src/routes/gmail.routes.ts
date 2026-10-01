import { Router } from "express";
import { z } from "zod";
import { env } from "../config/env";
import { requireAuth, requireOwnRoleOrMd, requireRole } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { pyClient } from "../services/pyClient";

const router = Router();

const VALID_ROLES = ["md", "desk1", "desk2", "desk3"];

router.use(requireAuth);
router.use(requireRole("md","desk1","desk2","desk3"));
// Security fix — previously any authenticated md/desk1/desk2/desk3 user
// could read, draft-reply on, or send as ANY other role's connected Gmail
// account just by changing the :role path param (requireRole above only
// confirms the CALLER has *some* valid desk role, never that :role is
// theirs). Every route below now also requires the URL's :role to match
// the caller's own role, except md (matching agents/gmail_agent.py's own
// documented design: "MD -> own inbox + can view all desks' emails").
//
// Applied PER-ROUTE below (not via router.use(requireOwnRoleOrMd("role"))
// at the top) — verified empirically that Express does not populate
// req.params from a route's own path pattern until that specific route
// layer is matched, so a path-less router.use() middleware here would see
// req.params as {} and reject every non-md caller unconditionally,
// breaking Gmail entirely for desk1/2/3 rather than fixing the
// cross-account bug (caught by tests/routes.gmail.test.ts's own
// own-account-succeeds cases — a gap the original unit-only coverage in
// middleware.auth.test.ts could not have caught, since it constructs
// req.params by hand rather than through real Express route matching).
const ownRole = requireOwnRoleOrMd("role");

router.get("/status/:role", ownRole, async (req, res, next) => {
  try {
    if (!VALID_ROLES.includes(req.params.role)) return res.status(400).json({ error: "Invalid role" });
    res.json(await pyClient.get(`/gmail/status/${req.params.role}`));
  } catch (err) {
    next(err);
  }
});

// Redirect the browser straight to FastAPI (127.0.0.1, same machine in dev),
// which itself redirects to Google's consent screen. This must be a real
// browser navigation, not a JSON fetch — the OAuth dance can't go through
// the shared-secret-gated JSON proxy pattern used elsewhere.
router.get("/connect/:role", ownRole, (req, res) => {
  if (!VALID_ROLES.includes(req.params.role)) return res.status(400).json({ error: "Invalid role" });
  res.redirect(`${env.fastapiUrl}/gmail/connect/${req.params.role}`);
});

router.get("/emails/:role", ownRole, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/gmail/emails/${req.params.role}`, { max_results: req.query.max_results, unread_only: req.query.unread_only }));
  } catch (err) {
    next(err);
  }
});

router.get("/search/:role", ownRole, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/gmail/search/${req.params.role}`, { query: req.query.query, max_results: req.query.max_results }));
  } catch (err) {
    next(err);
  }
});

router.get("/stats/:role", ownRole, async (req, res, next) => {
  try {
    res.json(await pyClient.get(`/gmail/stats/${req.params.role}`));
  } catch (err) {
    next(err);
  }
});

const categorizeSchema = z.object({ subject: z.string(), body: z.string() });

router.post("/categorize/:role", ownRole, validate(categorizeSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/categorize/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

const replySchema = z.object({ email: z.record(z.string(), z.unknown()), tone: z.string().optional(), extra_context: z.string().optional() });

router.post("/generate-reply/:role", ownRole, validate(replySchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/generate-reply/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

// Phase 63 — "show the final draft, then require explicit confirmation for
// that specific message" before any send. prepare-send issues a token
// bound to the exact text being shown as the draft; send-reply/send below
// now require it and fail if the text was edited since (see
// fastapi_service/routers/gmail.py's own docstrings for the full
// mechanism). Not yet called by this app's own UI (next-app/app/(dashboard)/
// gmail/page.tsx deliberately never wires up sending — see that file's
// comment) — this closes the backend gap so a future voice/UI send flow
// has a real confirmation boundary to call into, rather than inventing one
// under time pressure once that flow is built.
const prepareSendSchema = z.object({
  to_email: z.string().email(), subject: z.string(), body: z.string(),
  email_id: z.string().optional(), thread_id: z.string().optional(),
});

router.post("/prepare-send/:role", ownRole, validate(prepareSendSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/prepare-send/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

const sendReplySchema = z.object({
  email_id: z.string(), thread_id: z.string(), to_email: z.string().email(), subject: z.string(), body: z.string(),
  send_token: z.string().min(1),
});

router.post("/send-reply/:role", ownRole, validate(sendReplySchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/send-reply/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

const sendEmailSchema = z.object({ to_email: z.string().email(), subject: z.string(), body: z.string(), send_token: z.string().min(1) });

router.post("/send/:role", ownRole, validate(sendEmailSchema), async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/send/${req.params.role}`, req.body));
  } catch (err) {
    next(err);
  }
});

router.post("/mark-read/:role/:emailId", ownRole, async (req, res, next) => {
  try {
    res.json(await pyClient.post(`/gmail/mark-read/${req.params.role}/${req.params.emailId}`));
  } catch (err) {
    next(err);
  }
});

export default router;
