"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { AgentChat } from "@/components/shared/agent-chat";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";

// Port of web/src/pages/Accounts.tsx's CAChatTab — a real legacy feature
// deferred at Batch 3 (per your explicit 5-item scope) and tracked in
// NEXTAPP_MIGRATION_BACKLOG.md since. Per your instruction this batch,
// placed with Intelligence/AI work rather than Financial Operations.
// Reuses Batch 1's shared AgentChat pointed at POST /api/accounts/ask —
// the same smart_accounts.py-backed Q&A endpoint, no calculation
// duplicated. Backend gate: requireRole("md","desk3") on
// server/src/routes/accounts.routes.ts (same as the 5 already-migrated
// Accounts pages) — ACCOUNTS_ROLES reused, not duplicated.
function CaChatContent() {
  usePageHeader("CA Chat", "Ask about P&L, cash flow, GST, or salary");

  return <AgentChat endpoint="/api/accounts/ask" bodyKey="query" placeholder="Ask the CA agent…" emptyHint="Ask about P&L, cash flow, GST, or salary." />;
}

export default function CaChatPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <CaChatContent />
    </RequireRole>
  );
}
