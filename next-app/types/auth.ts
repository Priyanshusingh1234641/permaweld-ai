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

export type LoginResponse = AuthSession | MustResetResponse;

export function isMustReset(res: LoginResponse): res is MustResetResponse {
  return "mustReset" in res && res.mustReset === true;
}

// Shorthand for the still-md-only pages (dashboard, AI Command Center,
// Automation Center, Approval Center, Agent Insights) — see
// PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §5. As of Batch 2
// (BATCH2_COMPLETION_REPORT.md), desk1-4 have real content of their own on
// other pages (Data Entry, Sales, Tender, Quotations, Invoices) — this
// constant is not "every role but md is unsupported."
export const MD_ONLY = "md" as const;
