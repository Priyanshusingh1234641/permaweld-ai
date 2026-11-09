"use client";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { RiskBadge } from "@/components/ui/badge";
import { MailCheck } from "lucide-react";
import { useCollectionFollowupDrafts, useQueueCollectionFollowupDrafts } from "@/hooks/use-collection-intelligence";
import { formatInr } from "@/lib/utils/format";

const RISK_LEVEL: Record<string, "low" | "medium" | "high" | "critical"> = {
  LOW: "low",
  MEDIUM: "medium",
  HIGH: "high",
  CRITICAL: "critical",
};

// MASTER TASK v3, Part 8 — Collections Agent. TEST MODE only: "Queue"
// below only ever writes to the local TEST MODE outbox (agent_core/
// notifications/test_mode_outbox.py has no code path to a real sender
// at all) — see the Business Report Digest page for the shared outbox
// viewer. Every draft here reuses the EXACT same customer/risk/amount
// collection_priority already computes elsewhere on this page — no new
// risk calculation.
export function CollectionFollowupDraftsCard() {
  const drafts = useCollectionFollowupDrafts();
  const queueMutation = useQueueCollectionFollowupDrafts();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Collection Follow-up Drafts (TEST MODE)</CardTitle>
        <CardDescription>
          Draft payment-reminder messages for high/critical-risk customers — nothing here is ever sent to a real
          recipient. Queue to the local TEST MODE outbox for review.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {drafts.isLoading && <SectionSkeleton rows={2} />}
        {drafts.isError && <ErrorState description="Could not load follow-up drafts." onRetry={() => drafts.refetch()} />}
        {drafts.data && drafts.data.drafts.length === 0 && (
          <EmptyState icon={MailCheck} title="No drafts right now" description="No customer is currently at high/critical collection risk." />
        )}
        {drafts.data && drafts.data.drafts.length > 0 && (
          <>
            <Button size="sm" onClick={() => queueMutation.mutate()} disabled={queueMutation.isPending}>
              {queueMutation.isPending ? "Queueing..." : `Queue all ${drafts.data.drafts.length} draft(s) (TEST MODE)`}
            </Button>
            {queueMutation.data && (
              <p className="text-xs text-muted-foreground">
                Queued {queueMutation.data.queued.length} notification(s) to the local TEST MODE outbox — nothing was
                actually sent.
              </p>
            )}
            <ul className="space-y-2">
              {drafts.data.drafts.map((d) => (
                <li key={d.client_name} className="rounded-[var(--radius-control)] border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-foreground">{d.client_name}</span>
                    <RiskBadge level={RISK_LEVEL[d.risk] ?? "medium"} />
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">Outstanding: {formatInr(d.total_outstanding)}</p>
                  <p className="mt-1 whitespace-pre-wrap text-xs text-muted-foreground">{d.body}</p>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}
