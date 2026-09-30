import { AlertOctagon } from "lucide-react";

// Part 13 — CRITICAL project rule. OutstandingAgent (smart_accounts.py) is
// authoritative for outstanding totals; a separate SQLite forecasting
// pipeline reports a different figure (agent_core/orchestration/
// insight_combiner.py::check_outstanding_discrepancy()). This component
// NEVER averages, merges, or silently prefers either value.
//
// Important honesty note: ApprovalContext (what /agent-core/approvals
// actually persists and returns) does NOT carry the full discrepancy
// structure — only a generic count in its free-text `reason` field
// ("N data-source warning(s) attached — see insight.warnings", added by
// MultiAgentOrchestrator._maybe_create_candidate()). The full
// authoritative-vs-non-authoritative figures live only in the ephemeral
// /agent-core-test/workflow/test response, which the production UI never
// calls (see PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §7). This banner is
// therefore deliberately generic — it never fabricates the two figures it
// cannot see, it only surfaces that the backend itself flagged a
// discrepancy and names the authoritative source by policy.
export function hasDataSourceDiscrepancy(reason: string): boolean {
  return reason.toLowerCase().includes("data-source warning");
}

export function DiscrepancyNotice() {
  return (
    <div className="rounded-[var(--radius-card)] border border-warning/40 bg-warning-soft p-4">
      <div className="flex items-start gap-2.5 text-sm">
        <AlertOctagon className="mt-0.5 size-4 shrink-0 text-warning" />
        <div className="space-y-1">
          <p className="font-semibold text-foreground">DATA SOURCE DISCREPANCY FLAGGED</p>
          <p className="text-foreground/80">
            This recommendation was generated while at least one data-source discrepancy warning was attached to the
            underlying workflow run.
          </p>
          <p className="text-xs text-muted-foreground">
            Per project policy, OutstandingAgent (the Phase 2.5-corrected <code>smart_accounts.py</code> pipeline) is
            always the authoritative source for outstanding totals — a separate SQLite forecasting figure is never
            averaged, merged, or silently substituted for it, anywhere in this system.
          </p>
        </div>
      </div>
    </div>
  );
}
