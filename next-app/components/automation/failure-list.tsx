import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import type { FailureRecord } from "@/types/automation";
import { formatRelativeTime } from "@/lib/utils/format";
import { CheckCircle2 } from "lucide-react";

export function FailureList({ failures }: { failures: FailureRecord[] }) {
  if (failures.length === 0) {
    return <EmptyState icon={CheckCircle2} title="No recent failures" description="Nothing has failed in this process's tracked history." />;
  }
  return (
    <div className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
      {failures.map((f) => (
        <div key={f.failure_id} className="flex items-start justify-between gap-4 px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <p className="truncate text-sm font-medium text-foreground">{f.agent ?? f.component}</p>
              <Badge variant={f.recoverable ? "warning" : "danger"} className="text-[0.65rem]">
                {f.error_type}
              </Badge>
              {f.retry_count > 0 && (
                <span className="text-[0.65rem] text-muted-foreground">retry #{f.retry_count}</span>
              )}
            </div>
            <p className="mt-0.5 truncate text-xs text-muted-foreground" title={f.error_message}>
              {f.error_message}
            </p>
          </div>
          <span className="shrink-0 text-xs text-muted-foreground">{formatRelativeTime(f.timestamp)}</span>
        </div>
      ))}
    </div>
  );
}
