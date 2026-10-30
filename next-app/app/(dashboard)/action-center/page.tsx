"use client";
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, ShieldAlert } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge, RiskBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getActionCenter, approveAction, rejectAction, executeAction } from "@/lib/api/action-center";
import type { ActionIntent, ActionLifecycleStatus } from "@/types/action-center";

// Phase 38 — Management Action Center. Evolves Phase 37's Unified Business
// Intelligence ("what happened / what needs attention") into a controlled
// action workflow: every action shown here is a PROPOSAL only — approval
// and execution go through the existing Approval Center / Safe Action
// Framework (agent_core.approval / agent_core.actions), never a parallel
// mechanism. REVIEW_ONLY actions never show Approve/Reject/Execute — only
// a link to the real source page.

const SECTIONS: { status: ActionLifecycleStatus[]; title: string; description: string }[] = [
  { status: ["PROPOSED"], title: "Pending Actions", description: "Proposed but not yet decided." },
  { status: ["PENDING_APPROVAL"], title: "Awaiting Approval", description: "Under review, not yet decided." },
  { status: ["APPROVED"], title: "Approved", description: "Approved — ready to execute." },
  { status: ["EXECUTED"], title: "Executed", description: "The safe-action record was created." },
  { status: ["REJECTED", "CANCELLED", "FAILED"], title: "Rejected / Cancelled", description: "No longer actionable." },
  { status: ["REVIEW_ONLY"], title: "Review Only", description: "No approval or execution exists for these — open the real source page instead." },
];

function ActionCard({ action, busy, onApprove, onReject, onExecute }: { action: ActionIntent; busy: boolean; onApprove: () => void; onReject: () => void; onExecute: () => void }) {
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-foreground">{action.title}</p>
          {action.customer_display_name && <p className="text-xs text-muted-foreground">Customer: {action.customer_display_name}</p>}
        </div>
        <RiskBadge level={action.risk_level} />
      </div>

      <p className="mt-1.5 text-sm text-muted-foreground">
        <span className="font-medium text-foreground">Why: </span>
        {action.reason}
      </p>

      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>Source: {action.source_modules.join(", ") || action.source_insight_id}</span>
        {action.source_recommendation_reference?.recommendation && (
          <span>Already tracked in Recommendation Feed: &ldquo;{action.source_recommendation_reference.recommendation}&rdquo;</span>
        )}
        <span>Approval: {action.approval_required ? `${action.required_role.toUpperCase()} required` : "Not required (review only)"}</span>
        <Badge variant="neutral">{action.execution_status.replace(/_/g, " ")}</Badge>
        {/* Phase 39 — this record is persisted; HISTORICAL means its source
           insight is no longer in the current Business Intelligence
           response (most often because the underlying issue resolved) —
           its real decided/executed status above remains accurate either way. */}
        <Badge variant={action.source_status === "HISTORICAL" ? "neutral" : "info"}>{action.source_status}</Badge>
        <Link href={action.related_page} className="inline-flex items-center gap-1 text-primary hover:underline">
          Review <ArrowRight className="h-3 w-3" />
        </Link>
      </div>

      {(action.execution_result || action.failure_reason) && (
        <p className="mt-1.5 text-xs text-muted-foreground">
          {action.execution_result && <span>Result: {action.execution_result}</span>}
          {action.failure_reason && <span className="text-danger"> {action.execution_result ? "· " : ""}Failure reason: {action.failure_reason}</span>}
        </p>
      )}

      {action.approval_required && (
        <div className="mt-3 flex flex-wrap gap-2">
          {action.execution_status === "PROPOSED" || action.execution_status === "PENDING_APPROVAL" ? (
            <>
              <Button size="sm" onClick={onApprove} disabled={busy}>
                Approve
              </Button>
              <Button size="sm" variant="outline" onClick={onReject} disabled={busy}>
                Reject
              </Button>
            </>
          ) : null}
          {action.execution_status === "APPROVED" && (
            <Button size="sm" onClick={onExecute} disabled={busy}>
              Execute
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

export function ActionCenterContent() {
  usePageHeader("Action Center", "Proposed management actions from Unified Business Intelligence — every side-effect action requires human approval");
  const query = useQuery({ queryKey: ["action-center"], queryFn: getActionCenter, staleTime: 60_000 });
  const queryClient = useQueryClient();
  const [pendingId, setPendingId] = useState<string | null>(null);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["action-center"] });

  const approveMutation = useMutation({
    mutationFn: (actionId: string) => approveAction(actionId),
    onMutate: (actionId) => setPendingId(actionId),
    onSettled: () => setPendingId(null),
    onSuccess: invalidate,
  });
  const rejectMutation = useMutation({
    mutationFn: (actionId: string) => rejectAction(actionId),
    onMutate: (actionId) => setPendingId(actionId),
    onSettled: () => setPendingId(null),
    onSuccess: invalidate,
  });
  const executeMutation = useMutation({
    mutationFn: (actionId: string) => executeAction(actionId),
    onMutate: (actionId) => setPendingId(actionId),
    onSettled: () => setPendingId(null),
    onSuccess: invalidate,
  });

  if (query.isLoading) return <CardSkeleton />;
  if (query.isError || !query.data) {
    return <ErrorState description="Could not load the Action Center." onRetry={() => query.refetch()} />;
  }

  const data = query.data;

  return (
    // UI-match pass (app-wide sweep, batch 16) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the Kill-Switch banner (semantic danger colors kept as-is) and
    // every approve/reject/execute mutation below are untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      {data.kill_switch_active && (
        <div className="flex items-center gap-2 rounded-[var(--radius-control)] border border-danger bg-danger-soft p-3 text-sm text-danger">
          <ShieldAlert className="size-4" />
          Automation Kill Switch is ACTIVE — execution of any approved action is blocked until an authorized user deactivates it.
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="font-semibold text-foreground">{data.total_actions}</span>
        <span className="text-muted-foreground">total proposed action(s)</span>
      </div>

      {SECTIONS.map((section) => {
        const actions = data.actions.filter((a) => section.status.includes(a.execution_status));
        return (
          <Card key={section.title}>
            <CardHeader>
              <CardTitle>
                {section.title} <span className="text-xs font-normal text-muted-foreground">({actions.length})</span>
              </CardTitle>
              <CardDescription>{section.description}</CardDescription>
            </CardHeader>
            <CardContent>
              {actions.length === 0 ? (
                <p className="text-sm text-muted-foreground">Nothing here right now.</p>
              ) : (
                <ul className="space-y-3">
                  {actions.map((action) => (
                    <ActionCard
                      key={action.action_id}
                      action={action}
                      busy={pendingId === action.action_id}
                      onApprove={() => approveMutation.mutate(action.action_id)}
                      onReject={() => rejectMutation.mutate(action.action_id)}
                      onExecute={() => executeMutation.mutate(action.action_id)}
                    />
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        );
      })}

      {data.total_actions === 0 && (
        <EmptyState title="No actions right now" description="No current Business Intelligence attention item produced a proposed management action." />
      )}
    </div>
  );
}

export default function ActionCenterPage() {
  return (
    <RequireRole allow={["md"]}>
      <ActionCenterContent />
    </RequireRole>
  );
}
