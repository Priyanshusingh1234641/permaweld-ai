"use client";
import { useQuery } from "@tanstack/react-query";
import { getAuditLogEntries, verifyAuditLogChain } from "@/lib/api/audit-log";

// MASTER TASK v4, Phase 7 — the hash-chained, append-only audit log.

export function useAuditLogEntries(limit = 100, offset = 0) {
  return useQuery({ queryKey: ["audit-log-entries", limit, offset], queryFn: () => getAuditLogEntries(limit, offset), staleTime: 15_000 });
}

export function useAuditLogVerify() {
  return useQuery({ queryKey: ["audit-log-verify"], queryFn: verifyAuditLogChain, staleTime: 15_000 });
}
