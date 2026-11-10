"use client";
import * as React from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { ListChecks } from "lucide-react";
import { useRejectUnifiedPendingApproval, useUnifiedPendingApprovals } from "@/hooks/use-approvals";
import type { UnifiedPendingItem, UnifiedSourceType } from "@/types/approvals";

// MASTER TASK v4, Phase 7 — "ONE unified /approvals page lists all
// pending actions (quotes, payment reminders, stock/dispatch saves,
// outbound messages)." Reject is a real, generic action here (every
// underlying draft type's reject needs no type-specific input).
// Approve is a link to the item's own originating page — each draft
// type's real approve form needs its own input (a client name, edited
// challan entries, a channel/language choice, a full tender entry) that
// a single generic button here could never correctly capture.

const SOURCE_LABEL: Record<UnifiedSourceType, string> = {
  rfq: "Quotation (RFQ)",
  payment_chaser: "Payment reminder",
  challan: "Challan scan",
  tender: "Tender",
  whatsapp_outbound: "WhatsApp message",
  management_action: "Management action",
};

function PendingItemRow({ item }: { item: UnifiedPendingItem }) {
  const rejectMutation = useRejectUnifiedPendingApproval();
  const [reason, setReason] = React.useState("");
  const [showReject, setShowReject] = React.useState(false);
  const canReject = item.source_type !== "management_action"; // that one has its own real review/approve/reject flow already on this page

  return (
    <div className="space-y-2 border-b border-border p-4 last:border-b-0">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Badge variant="neutral">{SOURCE_LABEL[item.source_type]}</Badge>
            <p className="text-sm font-medium text-foreground">{item.title}</p>
          </div>
          {item.summary && <p className="mt-1 text-xs text-muted-foreground">{item.summary}</p>}
          <p className="mt-1 text-xs text-muted-foreground">
            {item.created_by ? `by ${item.created_by}` : ""} {item.created_at ? `· ${new Date(item.created_at).toLocaleString("en-IN")}` : ""}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Button size="sm" variant="outline" asChild>
            <Link href={item.related_page}>Review</Link>
          </Button>
          {canReject && (
            <Button size="sm" variant="outline" onClick={() => setShowReject((v) => !v)} disabled={rejectMutation.isPending}>
              Reject
            </Button>
          )}
        </div>
      </div>
      {canReject && showReject && (
        <div className="flex items-center gap-2">
          <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (optional)" className="max-w-sm" />
          <Button
            size="sm"
            onClick={() => rejectMutation.mutate({ sourceType: item.source_type, itemId: item.item_id, reason: reason.trim() || undefined })}
            disabled={rejectMutation.isPending}
          >
            {rejectMutation.isPending ? "Rejecting..." : "Confirm reject"}
          </Button>
        </div>
      )}
    </div>
  );
}

export function UnifiedPendingList() {
  const { data, isLoading, isError, refetch } = useUnifiedPendingApprovals();

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load pending actions." onRetry={() => refetch()} />;
  if (data.pending.length === 0) {
    return <EmptyState icon={ListChecks} title="Nothing pending" description="Every draft/review queue across the app is currently empty." />;
  }

  return <Card className="overflow-hidden p-0">{data.pending.map((item) => <PendingItemRow key={`${item.source_type}:${item.item_id}`} item={item} />)}</Card>;
}
