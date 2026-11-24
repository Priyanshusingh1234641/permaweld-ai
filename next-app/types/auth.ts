// Mirrors server/src/auth/jwt.ts's AccessClaims + the shapes
// server/src/routes/auth.routes.ts actually returns. Do not add fields
// the backend doesn't send.

export type Role = "md" | "desk1" | "desk2" | "desk3" | "desk4";

export interface AuthUser {
  username: string;
  role: Role;
  name: string;
}

export interface AuthSession {
  accessToken: string;
  user: AuthUser;
}

export interface MustResetResponse {
  mustReset: true;
  resetToken: string;
}

// Email-code login verification (LOGIN_EMAIL_CODE_MODE) —
// server/src/routes/auth.routes.ts's /login returns this instead of a
// real session when a code was just sent; /verify-code (same AuthSession
// shape as a normal login) completes it.
export interface PendingTwoFactorResponse {
  pendingTwoFactor: true;
  loginToken: string;
}

export type VerifyCodeResponse = AuthSession;

// Multi-person accounts — a shared login (e.g. "md") covering more than
// one real person. `available` (never the email itself — people sharing
// a login shouldn't see each other's addresses) drives the chooser's
// disabled/greyed-out state; server/src/routes/auth.routes.ts's /login
// still enforces the same block if an unavailable person is picked
// anyway.
export interface ChooseIdentityResponse {
  chooseIdentity: true;
  accountToken: string;
  people: { id: string; name: string; available: boolean }[];
}

export type LoginResponse = AuthSession | MustResetResponse | PendingTwoFactorResponse | ChooseIdentityResponse;

export function isMustReset(res: LoginResponse): res is MustResetResponse {
  return "mustReset" in res && res.mustReset === true;
}

export function isPendingTwoFactor(res: LoginResponse): res is PendingTwoFactorResponse {
  return "pendingTwoFactor" in res && res.pendingTwoFactor === true;
}

export function isChooseIdentity(res: LoginResponse): res is ChooseIdentityResponse {
  return "chooseIdentity" in res && res.chooseIdentity === true;
}

// POST /choose-person's own response — same shape family as /login's own
// (a chosen person can still need a code, or complete straight to a
// session).
export type ChoosePersonResponse = AuthSession | PendingTwoFactorResponse;

// Shorthand for the still-md-only pages (dashboard, AI Command Center,
// Automation Center, Approval Center, Agent Insights) — see
// PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §5. As of Batch 2
// (BATCH2_COMPLETION_REPORT.md), desk1-4 have real content of their own on
// other pages (Data Entry, Sales, Tender, Quotations, Invoices) — this
// constant is not "every role but md is unsupported."
export const MD_ONLY = "md" as const;
