"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useApprovals } from "@/hooks/use-approvals";
import { RequireRole } from "@/components/shared/auth-guard";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card } from "@/components/ui/card";
import { ApprovalRow } from "@/components/approvals/approval-row";
import { UnifiedPendingList } from "@/components/approvals/unified-pending-list";
import type { ApprovalState } from "@/types/approvals";
import { ShieldCheck } from "lucide-react";

// MASTER TASK v4, Phase 7 — "unified" is a distinct value from every
// real ApprovalState below (never collides with one), shown as the
// default/first tab.
const TABS: { value: ApprovalState | "all" | "unified"; label: string }[] = [
  { value: "unified", label: "All Pending Actions" },
  { value: "all", label: "All" },
  { value: "pending", label: "Pending" },
  { value: "under_review", label: "Under Review" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "executed", label: "Executed" },
  { value: "failed", label: "Failed" },
];

function ApprovalCenterContent() {
  usePageHeader("Approval Center", "Human-in-the-loop review queue for agent-generated recommendations");
  const [tab, setTab] = React.useState<ApprovalState | "all" | "unified">("unified");
  const { data, isLoading, isError, refetch } = useApprovals(tab === "all" || tab === "unified" ? undefined : tab);

  return (
    // UI-match pass (app-wide rollout, batch 3) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; approval fetching/review logic below is untouched.
    <div className="ai-workspace space-y-4">
      <Tabs value={tab} onValueChange={(v) => setTab(v as ApprovalState | "all" | "unified")}>
        <TabsList>
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value}>
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {/* MASTER TASK v4, Phase 7 — the unified list across every
            draft/review store in the app, not just this ApprovalEngine's
            own records. */}
        <TabsContent value="unified">
          <UnifiedPendingList />
        </TabsContent>
        {tab !== "unified" && (
          <TabsContent value={tab}>
            {isLoading && <SectionSkeleton rows={4} />}
            {isError && <ErrorState description="Could not load approvals." onRetry={() => refetch()} />}
            {data && data.approvals.length === 0 && (
              <EmptyState
                icon={ShieldCheck}
                title="No approvals in this state"
                description="Nothing to review right now — approvals appear here when a workflow produces a HIGH/CRITICAL-risk recommendation."
              />
            )}
            {data && data.approvals.length > 0 && (
              <Card className="overflow-hidden p-0">
                {data.approvals.map((a) => (
                  <ApprovalRow key={a.approval_id} approval={a} />
                ))}
              </Card>
            )}
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}

export default function ApprovalCenterPage() {
  return (
    <RequireRole allow={["md"]}>
      <ApprovalCenterContent />
    </RequireRole>
  );
}
