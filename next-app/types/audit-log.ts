// MASTER TASK v4, Phase 7 — the hash-chained, append-only audit log.
// Mirrors agent_core/integrations/audit_log.py exactly.
export interface AuditLogEntry {
  seq: number;
  timestamp: string;
  actor: string;
  action: string;
  details: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
}

export interface AuditLogVerifyResult {
  valid: boolean;
  total_entries: number;
  broken_at_seq: number | null;
  reason: string | null;
}
