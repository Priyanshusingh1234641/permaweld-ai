"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge, RiskBadge } from "@/components/ui/badge";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { getBusinessIntelligence } from "@/lib/api/business-intelligence";
import type { BusinessIntelligenceCategory, BusinessIntelligenceInsight } from "@/types/business-intelligence";

// Phase 37 — Unified Business Intelligence. Every figure below is read
// directly from agent_core/business_intelligence/service.py's response —
// this component never recomputes a count, a severity, or a ranking; it
// only groups and links the real insights that endpoint already returned.
const CATEGORY_META: Record<BusinessIntelligenceCategory, { label: string; href: string }> = {
  REVENUE_SALES_ATTENTION: { label: "Sales", href: "/sales-intelligence" },
  OUTSTANDING_CASH_ATTENTION: { label: "Cash / Outstanding", href: "/outstanding" },
  CUSTOMER_ATTENTION: { label: "Customer", href: "/recommendations" },
  QUOTATION_ATTENTION: { label: "Quotation", href: "/quotations" },
  STOCK_ATTENTION: { label: "Stock", href: "/stock-intelligence" },
  DATA_QUALITY_ATTENTION: { label: "Data Quality", href: "/customer-identity" },
  TALLY_ATTENTION: { label: "Tally", href: "/tally-connect" },
  BUSINESS_PERFORMANCE_ATTENTION: { label: "Performance", href: "/sales-intelligence" },
};

function InsightRow({ insight }: { insight: BusinessIntelligenceInsight }) {
  const meta = CATEGORY_META[insight.category];
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-foreground">{insight.title}</p>
        {insight.severity && <RiskBadge level={insight.severity.toLowerCase() as "low" | "medium" | "high" | "critical"} />}
      </div>
      <p className="mt-1 text-sm text-muted-foreground">{insight.summary}</p>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span>Source: {insight.source_modules.join(", ")}</span>
        <Badge variant="neutral" className="normal-case">
          {insight.data_quality.replace(/_/g, " ")}
        </Badge>
        {insight.existing_recommendation_reference && (
          <span>Already tracked in Recommendation Feed: &ldquo;{insight.existing_recommendation_reference.recommendation}&rdquo;</span>
        )}
        {meta && (
          <Link href={meta.href} className="inline-flex items-center gap-1 text-primary hover:underline">
            Open {meta.label} <ArrowRight className="h-3 w-3" />
          </Link>
        )}
      </div>
    </li>
  );
}

export function BusinessIntelligencePanel() {
  const query = useQuery({ queryKey: ["business-intelligence"], queryFn: () => getBusinessIntelligence(), staleTime: 5 * 60_000 });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Unified Business Intelligence</CardTitle>
        <CardDescription>
          Cross-module insights from Sales, Outstanding, Stock, Quotations, Customer Identity, and Tally — nothing here is a new
          calculation, only real figures those existing modules already computed.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {query.isLoading && <CardSkeleton />}
        {query.isError && <ErrorState description="Could not load Unified Business Intelligence." onRetry={() => query.refetch()} />}
        {query.data && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="font-semibold text-foreground">{query.data.total_insights}</span>
              <span className="text-muted-foreground">total insight(s)</span>
              <span className="text-muted-foreground">·</span>
              <span className="font-semibold text-foreground">
                {(query.data.counts_by_severity.CRITICAL ?? 0) + (query.data.counts_by_severity.HIGH ?? 0)}
              </span>
              <span className="text-muted-foreground">critical/high attention item(s)</span>
              <span className="text-muted-foreground">·</span>
              <span className="text-muted-foreground">
                {query.data.identity_summary.verified_customers} VERIFIED customer(s), {query.data.identity_summary.pending_identity_reviews} pending
                identity review(s)
              </span>
              <Badge variant={query.data.tally_status === "TALLY_NOT_CONNECTED" ? "neutral" : "success"}>
                {query.data.tally_status === "TALLY_NOT_CONNECTED" ? "TALLY NOT CONNECTED" : "TALLY CONNECTED"}
              </Badge>
            </div>

            <div className="flex flex-wrap gap-2">
              {(Object.keys(CATEGORY_META) as BusinessIntelligenceCategory[]).map((category) => (
                <Link
                  key={category}
                  href={CATEGORY_META[category].href}
                  className="rounded-[var(--radius-control)] border border-border px-2.5 py-1 text-xs text-foreground hover:bg-surface-muted"
                >
                  {CATEGORY_META[category].label}: <span className="font-semibold">{query.data!.counts_by_category[category] ?? 0}</span>
                </Link>
              ))}
            </div>

            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">What Needs Attention?</p>
              {query.data.what_needs_attention.length === 0 ? (
                <p className="text-sm text-muted-foreground">No attention items right now.</p>
              ) : (
                <ul className="space-y-2">
                  {query.data.what_needs_attention.slice(0, 6).map((insight) => (
                    <InsightRow key={insight.insight_id} insight={insight} />
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
