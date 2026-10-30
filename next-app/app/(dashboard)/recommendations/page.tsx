"use client";
import Link from "next/link";
import { ArrowRight, Lightbulb } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { RiskBadge } from "@/components/ui/badge";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useDailySummary } from "@/hooks/use-daily-intelligence";
import type { RecommendationFeedItem } from "@/types/daily-summary";

// Phase 12, Part 3 — Smart Business Recommendation Engine. Exposes
// fastapi_service/services/daily_summary.py::build_recommendation_feed()
// (a deterministic, non-LLM composition already computed inside the
// existing daily-summary endpoint Command Center also uses — same query
// key, same cache, no new API call) as its own dedicated, filterable feed.
// Every item shows what was recommended, WHY (the real data that produced
// it), its SOURCE, its DATA QUALITY, and a link to the page with the full
// detail — nothing here is generated beyond what that endpoint returns.
const SEVERITY_ORDER: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };

function RecommendationCard({ item }: { item: RecommendationFeedItem }) {
  const severity = item.severity.toLowerCase();
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-foreground">{item.recommendation}</p>
        <RiskBadge level={(["critical", "high", "medium", "low"].includes(severity) ? severity : "low") as "critical" | "high" | "medium" | "low"} />
      </div>
      <p className="mt-1.5 text-sm text-muted-foreground">
        <span className="font-medium text-foreground">Why: </span>
        {item.why}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>
          Source: <span className="font-medium text-foreground">{item.source}</span>
        </span>
        <span>
          Data: <span className="font-medium text-foreground">{item.data_quality}</span>
        </span>
        <Link href={item.related_page} className="inline-flex items-center gap-1 text-primary hover:underline">
          Open related page <ArrowRight className="h-3 w-3" />
        </Link>
      </div>
    </li>
  );
}

export function RecommendationsContent() {
  usePageHeader("Recommendations", "Deterministic, explainable recommendations built from real alerts and agent findings — no AI-generated advice");
  const summary = useDailySummary();

  if (summary.isLoading) return <CardSkeleton />;
  if (summary.isError || !summary.data) {
    return <ErrorState description="Could not load the recommendation feed." onRetry={() => summary.refetch()} />;
  }

  const feed = [...summary.data.recommendation_feed].sort(
    (a, b) => (SEVERITY_ORDER[a.severity.toLowerCase()] ?? 9) - (SEVERITY_ORDER[b.severity.toLowerCase()] ?? 9)
  );

  return (
    // UI-match pass (app-wide sweep, batch 14) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the severity-sorting and feed logic above is untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
    <Card>
      <CardHeader>
        <CardTitle>Recommendation Feed</CardTitle>
        <CardDescription>
          {summary.data.briefing.generated_by} Reuses OutstandingAgent&rsquo;s collection priority, InventoryAgent&rsquo;s
          reorder candidates, and every agent&rsquo;s own existing recommendations — nothing here is invented.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {feed.length === 0 ? (
          <EmptyState icon={Lightbulb} title="No recommendations right now" description="No real alert, finding, or agent recommendation currently exists to surface." />
        ) : (
          <ul className="space-y-3">
            {feed.map((item, i) => (
              <RecommendationCard key={i} item={item} />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
    </div>
  );
}

export default function RecommendationsPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <RecommendationsContent />
    </RequireRole>
  );
}
