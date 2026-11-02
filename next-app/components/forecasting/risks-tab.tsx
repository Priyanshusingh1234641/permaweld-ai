"use client";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { SourceBadge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { useBusinessRisks } from "@/hooks/use-forecasting";
import { classifyRiskSource } from "@/lib/domain/forecasting";
import { ShieldCheck } from "lucide-react";

// Port of web/src/pages/Forecasting.tsx's RisksTab —
// GET /api/forecasting/risks. Each risk card's data source differs
// (classifyRiskSource, lib/domain/forecasting.ts), so each gets its own
// label rather than one blanket badge — see that module's own comment for
// the full Collection Risk / SQLite-outstanding discrepancy explanation.

export function RisksTab() {
  const { data, isLoading, isError, refetch } = useBusinessRisks();

  if (isLoading) return <SectionSkeleton rows={3} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not load business risks." onRetry={() => refetch()} />;

  if (data.risks.length === 0) {
    return <EmptyState icon={ShieldCheck} title="No significant risks detected" description="Real-time risk checks did not flag anything this run." />;
  }

  return (
    <div className="space-y-3">
      {data.risks.map((r, i) => {
        const source = classifyRiskSource(r.category);
        return (
          <Reveal key={i} index={i}>
            <div className="rounded-[var(--radius-control)] border border-danger/40 bg-danger-soft p-4 text-sm">
              <div className="mb-1 flex flex-wrap items-center gap-2">
                <span className="font-semibold text-foreground">{r.category}</span>
                <span className="rounded-full bg-surface px-2 py-0.5 text-xs font-semibold text-foreground">{r.level}</span>
                <SourceBadge kind={source.kind} />
              </div>
              <p className="text-foreground/90">{r.risk}</p>
              <p className="mt-1 text-xs text-foreground/70">Impact: {r.impact}</p>
              <p className="mt-1 text-xs text-foreground/70">Mitigation: {r.mitigation}</p>
              <p className="mt-2 text-xs italic text-muted-foreground">{source.note}</p>
            </div>
          </Reveal>
        );
      })}
    </div>
  );
}
