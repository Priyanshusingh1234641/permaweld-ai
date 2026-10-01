import { NextFunction, Request, Response } from "express";
import { verifyAccessToken } from "../auth/jwt";

declare global {
  namespace Express {
    interface Request {
      user?: { username: string; role: string; name: string };
    }
  }
}

export function requireAuth(req: Request, res: Response, next: NextFunction) {
  const header = req.headers.authorization;
  if (!header?.startsWith("Bearer ")) {
    return res.status(401).json({ error: "Missing bearer token" });
  }
  try {
    req.user = verifyAccessToken(header.slice("Bearer ".length));
    next();
  } catch {
    return res.status(401).json({ error: "Invalid or expired token" });
  }
}

// Restricts a route group to specific desks (mirrors the old app's per-desk
// sidebar/page access — e.g. desk4 (Stock) was never able to reach Accounts).
export function requireRole(...roles: string[]) {
  return (req: Request, res: Response, next: NextFunction) => {
    if (!req.user || !roles.includes(req.user.role)) {
      return res.status(403).json({ error: "Not permitted for your desk" });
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
