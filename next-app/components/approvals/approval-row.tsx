import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { ApprovalStateBadge, DataQualityBadge, RiskBadge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/utils/format";
import type { ApprovalRecord } from "@/types/approvals";
import { hasDataSourceDiscrepancy } from "@/components/shared/discrepancy-warning";
import { AlertOctagon } from "lucide-react";

export function ApprovalRow({ approval }: { approval: ApprovalRecord }) {
  const flagged = hasDataSourceDiscrepancy(approval.context.reason);
  return (
    <Link
      href={`/approvals/${approval.approval_id}`}
      className="flex items-center gap-4 border-b border-border px-4 py-3 transition-colors last:border-b-0 hover:bg-surface-muted"
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <p className="truncate text-sm font-medium text-foreground">{approval.context.recommended_action}</p>
          {flagged && <AlertOctagon className="size-3.5 shrink-0 text-warning" />}
        </div>
        {/* MASTER TASK v2, Part A.5 — was raw internal agent/service names;
            a real count instead, never an internal class or module name. */}
        <p className="mt-0.5 truncate text-xs text-muted-foreground">
          {approval.context.supporting_agents.length} source{approval.context.supporting_agents.length === 1 ? "" : "s"} · {formatDateTime(approval.created_at)}
        </p>
      </div>
      <RiskBadge level={approval.context.risk_level} />
      <DataQualityBadge quality={approval.context.data_quality} />
      <ApprovalStateBadge state={approval.state} />
      <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
    </Link>
  );
}
