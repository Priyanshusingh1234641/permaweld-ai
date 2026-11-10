import { apiGet } from "./client";
import type { AuditLogEntry, AuditLogVerifyResult } from "@/types/audit-log";

// MASTER TASK v4, Phase 7 — md-only (server/src/routes/auditLog.routes.ts).

export function getAuditLogEntries(limit = 100, offset = 0) {
  return apiGet<{ entries: AuditLogEntry[]; total_entries: number }>(`/api/audit-log/entries?limit=${limit}&offset=${offset}`);
}

export function verifyAuditLogChain() {
  return apiGet<AuditLogVerifyResult>("/api/audit-log/verify");
}
