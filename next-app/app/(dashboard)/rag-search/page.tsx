"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { AgentChat } from "@/components/shared/agent-chat";
import { RAG_SEARCH_ROLES } from "@/lib/domain/roles";

// Port of web/src/pages/GlobalSearch.tsx — reuses Batch 1's shared
// AgentChat pointed at POST /api/search (same {query, history} ->
// {answer} shape it was generalized from). Backend gate:
// requireRole("md","desk1","desk2","desk3") on server/src/routes/search.routes.ts.
function RagSearchContent() {
  usePageHeader("RAG Search", "Ask anything — instant answers from your real business data");

  return (
    // UI-match pass (app-wide sweep, batch 14) — same `.ai-workspace`
    // token scope as the other pages. AgentChat is also reused inside
    // Tally's own page (components/tally/ai-chat-tab.tsx), so the scope
    // is applied here at the page level only, not inside the shared
    // component itself. Purely a token-cascade change.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <AgentChat
        endpoint="/api/search"
        bodyKey="query"
        placeholder="Ask about sales, stock, billing, tenders…"
        emptyHint='Try: "total revenue this year" or "stock status of OMEGA"'
      />
    </div>
  );
}

export default function RagSearchPage() {
  return (
    <RequireRole allow={RAG_SEARCH_ROLES}>
      <RagSearchContent />
    </RequireRole>
  );
}
