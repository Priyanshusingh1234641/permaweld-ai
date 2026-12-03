import { NextFunction, Request, Response } from "express";
import { verifyAccessToken } from "../auth/jwt";
import { getUser } from "../auth/users";

declare global {
  namespace Express {
    interface Request {
      // `name` is the PERSON's display name once one is known (multi-
      // person accounts — auth/jwt.ts's AccessClaims), falling back to
      // the account's own shared name otherwise; `personId` identifies
      // which PersonRecord, for per-person trusted-device checks.
      user?: { username: string; role: string; name: string; personId?: string };
    }
  }
}

// RBAC audit fix (2026-11-19, Fix 3) — before this, requireAuth only ever
// checked the JWT's own signature/expiry: a deleted, disabled, or
// password-reset-revoked user's already-issued access token kept working
// for its full 15-minute life regardless (routes/auth.routes.ts's
// /refresh was the only place any of that was ever re-checked, and only
// at refresh time). This re-checks the user's live status on every
// request instead — briefly cached (not a disk read per request) since
// this app's user store is a flat JSON file read fresh on every
// loadUsers() call.
//
// Deliberately keyed by username only (not by the specific
// tokenVersion a given request's token carries) — one entry always
// holds the user's CURRENT live status, and the per-request comparison
// against that request's own token claims happens in requireAuth below,
// not in the cache itself.
interface CachedUserStatus {
  exists: boolean;
  active: boolean;
  tokenVersion: number;
  expiresAt: number;
}

const USER_STATUS_CACHE_TTL_MS = 5000;
const userStatusCache = new Map<string, CachedUserStatus>();

function getUserStatus(username: string): CachedUserStatus {
  const cached = userStatusCache.get(username);
  const now = Date.now();
  if (cached && cached.expiresAt > now) return cached;

  const user = getUser(username);
  const status: CachedUserStatus = user
    ? { exists: true, active: user.active !== false, tokenVersion: user.tokenVersion ?? 0, expiresAt: now + USER_STATUS_CACHE_TTL_MS }
    : { exists: false, active: false, tokenVersion: 0, expiresAt: now + USER_STATUS_CACHE_TTL_MS };
  userStatusCache.set(username, status);
  return status;
}

// Test-only seam (also safe to call from anywhere that wants revocation
// to take effect before the TTL naturally expires — not wired up
// anywhere today, since "cached briefly" was the explicit brief; a few
// seconds of delay before a disable/delete takes full effect is an
// accepted trade-off, matching this app's existing tokenVersion/
// /refresh precedent).
export function clearUserStatusCache(): void {
  userStatusCache.clear();
}

export function requireAuth(req: Request, res: Response, next: NextFunction) {
  const header = req.headers.authorization;
  if (!header?.startsWith("Bearer ")) {
    return res.status(401).json({ error: "Missing bearer token" });
  }
  try {
    const claims = verifyAccessToken(header.slice("Bearer ".length));

    // A token with no tokenVersion claim at all is a legacy shape (one
    // minted before this fix, or by a test's own bare
    // signAccessToken({username,role,name}) call) — skip the revocation
    // check for it rather than rejecting outright. It still expires
    // naturally within 15 minutes regardless, same accepted trade-off
    // the /refresh-only check already documented before this fix.
    if (claims.tokenVersion !== undefined) {
      const status = getUserStatus(claims.username);
      if (!status.exists || !status.active || status.tokenVersion !== claims.tokenVersion) {
        return res.status(401).json({ error: "Session invalidated — please log in again" });
      }
    }

    req.user = claims;
    next();
  } catch {
    return res.status(401).json({ error: "Invalid or expired token" });
  }
}

// Restricts a route group to specific desks (mirrors the old app's per-desk
// sidebar/page access — e.g. desk4 (Stock) was never able to reach Accounts).
//
// Urgent fix, 2026-12-03: this used to return the same flat "Not permitted
// for your desk" no matter what the request was DOING — a blocked POST
// (save/create) and a blocked GET (view) read identically, and the
// frontend's describeError() then hard-coded "...permission to view this"
// on top, so a desk blocked from SAVING an invoice was told they couldn't
// VIEW it. The message is now built from the HTTP method, so a save/edit/
// delete refusal names itself correctly without needing a resource name
// here (describeError on the frontend adds the specific resource, e.g.
// "sales invoices", when it has one).
function verbFor(method: string): string {
  switch (method) {
    case "GET":
      return "view";
    case "DELETE":
      return "delete";
    case "POST":
      return "create";
    default:
      return "edit"; // PUT/PATCH
  }
}

export function requireRole(...roles: string[]) {
  return (req: Request, res: Response, next: NextFunction) => {
    if (!req.user || !roles.includes(req.user.role)) {
      return res.status(403).json({ error: `Your role does not have permission to ${verbFor(req.method)} this.` });
    }
    next();
  };
}

// Phase 14, Part 4 — this exact function (same message, same status code,
// same role check) was independently duplicated verbatim in
// admin.routes.ts, backup.routes.ts, scheduler.routes.ts, and
// settings.routes.ts (Phase 10 finding #5: a future edit to one copy
// without the others would silently create an inconsistency). Consolidated
// here as the single shared implementation — every one of those 4 files
// now imports this instead of defining its own copy. Message and behavior
// are unchanged from the original 4 copies, so no route's response body or
// status code changes as a result of this consolidation.
export function requireMd(req: Request, res: Response, next: NextFunction) {
  if (req.user?.role !== "md") return res.status(403).json({ error: "Only MD can perform this action" });
  next();
}

// Restricts a route whose path carries a `:role` param representing WHOSE
// resource is being accessed (e.g. a per-desk connected Gmail inbox) to
// that same desk's own authenticated user — md is the sole exception,
// matching agents/gmail_agent.py's own stated design ("MD -> own inbox +
// can view all desks' emails; Desk1/2/3 -> own inbox only"). Without this,
// requireRole(...) alone only confirms the CALLER has some valid desk
// role, never that the `:role` in the URL belongs to them — any
// desk1/2/3/md user could otherwise read or send as ANY other role's
// connected account merely by changing the path param.
export function requireOwnRoleOrMd(paramName = "role") {
  return (req: Request, res: Response, next: NextFunction) => {
    const targetRole = req.params[paramName];
    if (req.user?.role === "md" || req.user?.role === targetRole) return next();
    return res.status(403).json({ error: "You can only access your own account" });
  };
}
