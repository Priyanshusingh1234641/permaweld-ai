"use client";
import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useApproval } from "@/hooks/use-approvals";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApprovalStateBadge, DataQualityBadge, RiskBadge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/utils/format";
import { ApprovalActions } from "./approval-actions";
import { DiscrepancyNotice, hasDataSourceDiscrepancy } from "@/components/shared/discrepancy-warning";
import { Separator } from "@/components/ui/separator";

export function ApprovalDetailView({ id }: { id: string }) {
  usePageHeader("Approval Detail", id);
  const { data: approval, isLoading, isError, refetch } = useApproval(id);

  if (isLoading) return <CardSkeleton />;
  if (isError || !approval) return <ErrorState description="Could not load this approval." onRetry={() => refetch()} />;

  const flagged = hasDataSourceDiscrepancy(approval.context.reason);

  return (
    <div className="space-y-6">
      <Link href="/approvals" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ChevronLeft className="size-4" /> Back to Approval Center
      </Link>

      {flagged && <DiscrepancyNotice />}

      <Card>
        <CardHeader className="flex flex-row items-start justify-between space-y-0">
          <div>
            <CardTitle className="text-lg">{approval.context.recommended_action}</CardTitle>
            <p className="mt-1 font-mono text-xs text-muted-foreground">{approval.approval_id}</p>
          </div>
          <ApprovalStateBadge state={approval.state} />
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-foreground/80">{approval.context.reason}</p>

          <div className="flex flex-wrap gap-2">
            <RiskBadge level={approval.context.risk_level} />
            <DataQualityBadge quality={approval.context.data_quality} />
          </div>

          <Separator />

          <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
            <div>
              {/* MASTER TASK v2, Part A.5 — was raw internal agent/service
                  names; a real count instead. */}
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Supporting sources</dt>
              <dd className="mt-1 text-foreground">{approval.context.supporting_agents.length || "—"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Event ID</dt>
              <dd className="mt-1 font-mono text-xs text-foreground">{approval.context.event_id}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Captured at</dt>
              <dd className="mt-1 text-foreground">{formatDateTime(approval.context.captured_at)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Expires at</dt>
              <dd className="mt-1 text-foreground">{formatDateTime(approval.expires_at)}</dd>
            </div>
            {approval.reviewer && (
              <div>
                <dt className="text-xs uppercase tracking-wide text-muted-foreground">Reviewer</dt>
                <dd className="mt-1 text-foreground">
                  {approval.reviewer} ({approval.reviewer_role})
                </dd>
              </div>
            )}
            {approval.decision_reason && (
              <div>
                <dt className="text-xs uppercase tracking-wide text-muted-foreground">Decision note</dt>
                <dd className="mt-1 text-foreground">{approval.decision_reason}</dd>
              </div>
            )}
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Actions</CardTitle>
        </CardHeader>
        <CardContent>
          <ApprovalActions approvalId={approval.approval_id} state={approval.state} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Audit Trail</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="space-y-3 border-l border-border pl-4">
            {approval.history.map((entry, i) => (
              <li key={i} className="relative text-sm">
                <span className="absolute -left-[21px] top-1 size-2 rounded-full bg-accent" />
                <p className="font-medium text-foreground">{entry.event}</p>
                <p className="text-xs text-muted-foreground">{formatDateTime(entry.timestamp)}</p>
                {Object.entries(entry)
                  .filter(([k]) => !["event", "timestamp", "state"].includes(k))
                  .map(([k, v]) => (
                    <p key={k} className="text-xs text-muted-foreground">
                      {k}: {String(v)}
                    </p>
                  ))}
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </div>
  );
}
