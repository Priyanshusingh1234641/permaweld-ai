"use client";
import Link from "next/link";
import { usePageHeader } from "@/hooks/use-page-header";
import { useApprovals } from "@/hooks/use-approvals";
import { RequireRole } from "@/components/shared/auth-guard";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent } from "@/components/ui/card";
import { ApprovalStateBadge, DataQualityBadge, RiskBadge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/utils/format";
import { DiscrepancyNotice, hasDataSourceDiscrepancy } from "@/components/shared/discrepancy-warning";
import { Reveal } from "@/components/motion/stagger";
import { Sparkles } from "lucide-react";
import type { RiskCategory } from "@/types/approvals";

const RISK_ORDER: RiskCategory[] = ["critical", "high", "medium", "low"];

function InsightsContent() {
  usePageHeader("Insights Center", "Every insight here is a real automated finding — not a separate, fabricated feed");
  const { data, isLoading, isError, refetch } = useApprovals();

  if (isLoading) return <SectionSkeleton rows={5} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not load insights." onRetry={() => refetch()} />;

  if (data.approvals.length === 0) {
    return (
      <EmptyState
        icon={Sparkles}
        title="No insights yet"
        description="Insights appear here once a multi-agent workflow produces a HIGH/CRITICAL-risk finding or a correlated risk — none has run in this backend process yet."
      />
    );
  }

  const byRisk = RISK_ORDER.map((risk) => ({
    risk,
    items: data.approvals.filter((a) => a.context.risk_level === risk),
  })).filter((g) => g.items.length > 0);

  return (
    // UI-match pass (app-wide sweep, batch 14) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the risk-grouping logic and discrepancy-flagging below are
    // untouched.
    <div className="ai-workspace space-y-8">
      {/* MASTER TASK v2, Part A.5 — was a raw "/agent-core/approvals ...
          ApprovalCandidate" developer-plumbing banner; this is the same
          real explanation in plain business language. */}
      <p className="rounded-[var(--radius-control)] border border-border bg-surface-muted px-3 py-2 text-xs text-muted-foreground">
        Every card below is a real automated finding, grouped by risk level.
      </p>
      {byRisk.map(({ risk, items }) => (
        <section key={risk} className="space-y-3">
          <div className="flex items-center gap-2">
            <RiskBadge level={risk} />
            <h2 className="font-display text-sm font-semibold text-foreground">{items.length} finding(s)</h2>
          </div>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {items.map((a, i) => {
              const flagged = hasDataSourceDiscrepancy(a.context.reason);
              return (
                <Reveal key={a.approval_id} index={i}>
                  <Link href={`/approvals/${a.approval_id}`}>
                    {/* Visual acceptance audit — hover:shadow-popover was a
                        pre-existing, silent no-op: .shadow-popover is a plain,
                        UNLAYERED CSS class (not a Tailwind utility), and
                        unlayered CSS always beats Tailwind's @layer utilities
                        regardless of specificity (confirmed live via computed
                        style, not assumed — see metric-card.tsx's full
                        diagnosis). Fixed with the arbitrary-value form plus
                        Tailwind's trailing `!important` modifier. */}
                    <Card className="h-full transition-shadow hover:shadow-[var(--shadow-popover)]!">
                      <CardContent className="flex h-full flex-col gap-2 p-5">
                        <p className="text-sm font-medium text-foreground">{a.context.recommended_action}</p>
                        <p className="line-clamp-3 flex-1 text-xs text-muted-foreground">{a.context.reason}</p>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <DataQualityBadge quality={a.context.data_quality} />
                          <ApprovalStateBadge state={a.state} />
                        </div>
                        {/* MASTER TASK v2, Part A.5 — was raw internal agent/
                            service names (e.g. "InventoryAgent,
                            stock_intelligence_service"); a real finding's
                            own real count/timestamp instead, never an
                            internal class or module name. */}
                        <p className="text-xs text-muted-foreground">
                          {a.context.supporting_agents.length} source{a.context.supporting_agents.length === 1 ? "" : "s"} · {formatDateTime(a.created_at)}
                        </p>
                        {flagged && <DiscrepancyNotice />}
                      </CardContent>
                    </Card>
                  </Link>
                </Reveal>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}

export default function InsightsPage() {
  return (
    <RequireRole allow={["md"]}>
      <InsightsContent />
    </RequireRole>
  );
}
