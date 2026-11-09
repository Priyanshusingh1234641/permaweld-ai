"use client";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MailCheck } from "lucide-react";
import { useQuotationFollowupDrafts, useQueueQuotationFollowupDrafts } from "@/hooks/use-quotation-followup";

// MASTER TASK v3, Part 8 — Tender & Quotation Agent. TEST MODE only:
// "Queue" below only ever writes to the local TEST MODE outbox
// (agent_core/notifications/test_mode_outbox.py has no code path to a
// real sender at all). Every draft here reuses the EXACT same "pending,
// no recorded follow-up within the configured window" detection the
// existing Sweep button already uses — no new staleness rule.
export function QuotationFollowupDraftsCard() {
  const drafts = useQuotationFollowupDrafts();
  const queueMutation = useQueueQuotationFollowupDrafts();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Quotation Follow-up Drafts (TEST MODE)</CardTitle>
        <CardDescription>
          Draft follow-up messages for pending quotations with no recorded response — nothing here is ever sent to a
          real recipient. Queue to the local TEST MODE outbox for review.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {drafts.isLoading && <SectionSkeleton rows={2} />}
        {drafts.isError && <ErrorState description="Could not load follow-up drafts." onRetry={() => drafts.refetch()} />}
        {drafts.data && drafts.data.drafts.length === 0 && (
          <EmptyState icon={MailCheck} title="No drafts right now" description="No pending quotation is currently due for a follow-up." />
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
                <li key={d.quote_no} className="rounded-[var(--radius-control)] border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-foreground">{d.client_name}</span>
                    <span className="text-xs text-muted-foreground">{d.quote_no}</span>
                  </div>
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
