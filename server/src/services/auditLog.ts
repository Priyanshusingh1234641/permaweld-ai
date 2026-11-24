import { pyClient } from "./pyClient";

// Shared by admin.routes.ts (the original caller) and auth.routes.ts
// (login-blocked events) — FastAPI's hash-chained audit log
// (/audit-log/record) is the single append point; every caller outside
// that Python process goes through this one function, never a bespoke
// pyClient.post() per call site. Best-effort: never blocks or masks the
// real action/response it's recording.
export async function recordAudit(actor: string, action: string, details: Record<string, unknown>): Promise<void> {
  try {
    // FastAPI's audit_log router takes `role` as a query param on every
    // route — never part of the JSON body.
    await pyClient.post("/audit-log/record?role=md", { actor, action, details });
  } catch (err: any) {
    console.warn(`[auditLog] failed to write audit log entry for ${action}:`, err.message);
  }
}
