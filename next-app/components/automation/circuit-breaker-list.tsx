import { CircuitBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import type { CircuitBreakerState } from "@/types/automation";
import { Zap } from "lucide-react";

export function CircuitBreakerList({ breakers }: { breakers: Record<string, CircuitBreakerState> }) {
  const entries = Object.entries(breakers);
  if (entries.length === 0) {
    return (
      <EmptyState
        icon={Zap}
        title="No circuit breakers tracked yet"
        description="A breaker is created the first time an agent is dispatched — none has run in this process yet."
      />
    );
  }
  return (
    <div className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
      {entries.map(([key, breaker]) => (
        <div key={key} className="flex items-center justify-between px-4 py-3">
          <div>
            <p className="text-sm font-medium text-foreground">{key}</p>
            <p className="text-xs text-muted-foreground">
              {breaker.consecutive_failures}/{breaker.failure_threshold} consecutive failures · {breaker.recovery_timeout_seconds}s recovery
            </p>
          </div>
          <CircuitBadge state={breaker.state} />
        </div>
      ))}
    </div>
  );
}
