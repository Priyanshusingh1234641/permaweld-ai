"use client";
import Link from "next/link";
import {
  IndianRupee,
  Landmark,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  ArrowUpRight,
  ArrowRight,
  Receipt,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge, RiskBadge, SourceBadge } from "@/components/ui/badge";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { GaugeChart } from "@/components/dashboard/gauge-chart";
import { MiniSparkline } from "@/components/dashboard/mini-sparkline";
import { useDailySummary } from "@/hooks/use-daily-intelligence";
import { useSnapshotHistory, useDailyComparison } from "@/hooks/use-daily-snapshot";
import { useAuthStore } from "@/stores/auth-store";
import { formatCompactInr, formatNumber, formatRelativeTime } from "@/lib/utils/format";
import type { CollectionPriorityClient, DailySummary, RecommendationFeedItem } from "@/types/daily-summary";
import type { DailyComparison, DailySnapshot } from "@/types/daily-snapshot";

// UI-match pass (Phase 2/3) — bento-grid business cards rebuilt to match
// the supplied reference video's card shapes (small stat tile, dark
// "live" trend card, big-number-plus-gauge card, profile card, stacked
// chips, itemized list, security CTA, AI insight callout). Every value
// below reads from data this app already fetches for Command Deck
// (useDailySummary — zero extra network calls for most cards) plus the
// existing Daily Snapshot history/comparison endpoints (also already
// md-only, already used elsewhere). No card here invents a Permaweld
// feature the reference showed but this business doesn't have (e.g. the
// reference's literal "Credit Card in Wallet" became a real outstanding
// aging-bucket breakdown, not a fabricated card product).
//
// Visual acceptance audit — added the translateY hover-lift
// (hover:-translate-y-1) alongside the shadow elevation these cards
// already had, matching the reference's own revealed source
// (`motion.div whileHover={{ y: -5 }}`) as pure CSS rather than adding
// framer-motion, same component-scoped approach as MetricCard. Also
// fixed a pre-existing, silent no-op bug in the shadow half of this
// same hover (predates this audit, present in the original Command
// Deck pass): `hover:shadow-popover` never applied anything, for two
// stacked reasons — `.shadow-popover` is a plain CSS class, not a
// registered Tailwind utility, AND (confirmed live, not assumed) it
// and `.shadow-card` are unlayered CSS in globals.css, which always
// beats Tailwind's `@layer utilities` regardless of specificity. Fixed
// with the arbitrary-value form plus Tailwind's trailing `!important`
// modifier — see MetricCard's own comment for the full diagnosis.

const ROLE_LABEL: Record<string, string> = {
  md: "Managing Director",
  desk1: "Sales Desk",
  desk2: "Tender Desk",
  desk3: "Accounts Desk",
  desk4: "Stock Desk",
};

const AGING_BUCKETS: { key: string; label: string }[] = [
  { key: "days_0_30", label: "0–30 days" },
  { key: "days_30_60", label: "30–60 days" },
  { key: "days_60_90", label: "60–90 days" },
  { key: "days_90_180", label: "90–180 days" },
];

function TodaysSalesCard({ s }: { s: DailySummary }) {
  const day = s.sales.most_recent_day;
  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="flex items-center justify-between gap-3 p-4">
        <div>
          <p className="text-xs uppercase tracking-wide text-muted-foreground">
            {day.is_today ? "Today's Sales" : "Most Recent Sales"}
          </p>
          <p className="mt-1 text-xl font-semibold text-foreground">{formatCompactInr(day.revenue)}</p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {typeof day.transaction_count === "number" ? `${formatNumber(day.transaction_count)} transactions` : "—"}
          </p>
        </div>
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-data-accent-soft">
          <IndianRupee className="size-5 text-data-accent" />
        </span>
      </CardContent>
    </Card>
  );
}

function LiveActivityCard({ snapshots, s }: { snapshots: DailySnapshot[]; s: DailySummary }) {
  const trend = [...snapshots]
    .sort((a, b) => a.snapshot_date.localeCompare(b.snapshot_date))
    .map((snap) => snap.sales.most_recent_recorded_revenue)
    .filter((v): v is number => typeof v === "number");

  return (
    <Card className="overflow-hidden border-transparent bg-data-accent text-data-accent-foreground">
      <CardContent className="space-y-2 p-4">
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium uppercase tracking-wide text-data-accent-foreground/70">Sales Activity</p>
          {s.sales.most_recent_day.is_today && (
            <Badge className="border-transparent bg-data-accent-foreground/15 text-data-accent-foreground">● Live</Badge>
          )}
        </div>
        <p className="text-xl font-semibold">{formatCompactInr(s.sales.most_recent_day.revenue)}</p>
        {trend.length >= 2 ? (
          <MiniSparkline data={trend} />
        ) : (
          <p className="text-xs text-data-accent-foreground/70">Trend needs at least two daily snapshots.</p>
        )}
      </CardContent>
    </Card>
  );
}

function OutstandingHealthCard({ s, comparison }: { s: DailySummary; comparison?: DailyComparison }) {
  const total = s.outstanding.data.total_outstanding?.total_outstanding;
  const overduePct = s.outstanding.data.overdue_analysis?.overdue_90_plus_pct_of_total;
  const healthPct = typeof overduePct === "number" ? 100 - overduePct : undefined;
  const change = comparison?.status === "AVAILABLE" ? comparison.comparisons.outstanding : undefined;

  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="flex items-center justify-between gap-4 p-4">
        <div>
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Outstanding</p>
          <p className="mt-1 text-xl font-semibold text-foreground">{formatCompactInr(total)}</p>
          {change && typeof change.percentage_change === "number" ? (
            <p className="mt-0.5 flex items-center gap-1 text-xs text-muted-foreground">
              <ArrowUpRight className={`size-3.5 ${change.percentage_change <= 0 ? "rotate-90 text-success" : "text-danger"}`} />
              {Math.abs(change.percentage_change).toFixed(1)}% vs last snapshot
            </p>
          ) : (
            <p className="mt-0.5 text-xs text-muted-foreground">No prior snapshot yet</p>
          )}
        </div>
        {typeof healthPct === "number" ? (
          <div className="flex shrink-0 flex-col items-center gap-1">
            <GaugeChart percent={healthPct} size={84} />
            <p className="text-[10px] text-muted-foreground">within 90 days</p>
          </div>
        ) : (
          <Landmark className="size-8 shrink-0 text-data-accent" />
        )}
      </CardContent>
    </Card>
  );
}

function ProfileCard({ s }: { s: DailySummary }) {
  const user = useAuthStore((state) => state.user);
  if (!user) return null;

  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="flex flex-col items-center gap-3 p-4 text-center">
        <span className="flex size-14 items-center justify-center rounded-full bg-accent-soft text-lg font-semibold text-accent">
          {user.name.slice(0, 1).toUpperCase()}
        </span>
        <div>
          <p className="text-sm font-semibold text-foreground">{user.name}</p>
          <p className="text-xs text-muted-foreground">{ROLE_LABEL[user.role] ?? user.role}</p>
        </div>
        <div className="grid w-full grid-cols-3 gap-1 border-t border-border pt-2 text-center">
          <div>
            <p className="text-sm font-semibold text-foreground">{formatNumber(s.outstanding.data.total_outstanding?.overdue_count)}</p>
            <p className="text-[10px] uppercase text-muted-foreground">Overdue</p>
          </div>
          <div>
            <p className="text-sm font-semibold text-foreground">{formatNumber(s.sales.most_recent_day.transaction_count)}</p>
            <p className="text-[10px] uppercase text-muted-foreground">Txns Today</p>
          </div>
          <div>
            <p className="text-sm font-semibold text-foreground">{formatNumber(s.stock.data.summary?.low_stock)}</p>
            <p className="text-[10px] uppercase text-muted-foreground">Low Stock</p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function AgingStackCard({ s }: { s: DailySummary }) {
  const buckets = s.outstanding.data.aging_analysis?.buckets ?? {};
  const entries = AGING_BUCKETS.map((b) => ({ ...b, value: buckets[b.key] })).filter((b) => typeof b.value === "number");

  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="p-4">
        <p className="mb-2 text-xs uppercase tracking-wide text-muted-foreground">Outstanding by Age</p>
        {entries.length === 0 ? (
          <EmptyState icon={Landmark} title="No aging data yet" />
        ) : (
          <div className="relative h-20">
            {entries.slice(0, 3).map((b, i) => (
              <div
                key={b.key}
                className="absolute flex h-14 w-full items-center justify-between rounded-xl border border-border bg-surface px-3 shadow-card"
                style={{ top: i * 10, zIndex: entries.length - i, opacity: 1 - i * 0.12 }}
              >
                <span className="text-xs text-muted-foreground">{b.label}</span>
                <span className="text-sm font-semibold text-foreground">{formatCompactInr(b.value)}</span>
              </div>
            ))}
          </div>
        )}
        <Link href="/outstanding" className="mt-3 flex items-center justify-center gap-1 text-xs font-medium text-accent hover:underline">
          View All Outstanding <ArrowRight className="size-3.5" />
        </Link>
      </CardContent>
    </Card>
  );
}

function CollectionPriorityCard({ priority }: { priority: CollectionPriorityClient[] }) {
  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="p-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Collection Priority</p>
          <Link href="/outstanding" className="text-accent">
            <ArrowUpRight className="size-3.5" />
          </Link>
        </div>
        {priority.length === 0 ? (
          <EmptyState icon={Landmark} title="Nothing overdue" description="No clients currently need collection follow-up." />
        ) : (
          <ul className="space-y-2">
            {priority.slice(0, 3).map((c) => (
              <li key={c.client} className="flex items-center justify-between gap-2 text-sm">
                <span className="truncate text-foreground">{c.client}</span>
                <span className="flex items-center gap-1.5 shrink-0">
                  <RiskBadge level={c.risk.toLowerCase() as "low" | "medium" | "high" | "critical"} />
                  <span className="font-medium text-foreground">{formatCompactInr(c.total_pending)}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function AutomationSafetyCard({ s }: { s: DailySummary }) {
  const automation = s.automation_status;
  const killActive = automation?.kill_switch?.active;

  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="flex flex-col items-center gap-2 p-4 text-center">
        {killActive ? <ShieldAlert className="size-7 text-danger" /> : <ShieldCheck className="size-7 text-data-accent" />}
        <p className="text-sm font-semibold text-foreground">{killActive ? "Kill Switch Active" : "Automation Safety"}</p>
        <p className="text-xs text-muted-foreground">
          {automation?.status === "DATA_NOT_AVAILABLE" || !automation
            ? "Automation status unavailable right now."
            : killActive
              ? "Workflows are paused pending review."
              : `${automation.system_status ?? "unknown"} · ${formatNumber(automation.active_workflows)} active workflow(s)`}
        </p>
        <Link
          href="/automation"
          className="mt-1 rounded-full bg-data-accent px-4 py-1.5 text-xs font-medium text-data-accent-foreground transition-opacity hover:opacity-90"
        >
          Review Automation
        </Link>
      </CardContent>
    </Card>
  );
}

function TopInsightCard({ top }: { top?: RecommendationFeedItem }) {
  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="p-4">
        <div className="mb-1.5 flex items-center justify-between">
          <p className="flex items-center gap-1.5 text-xs uppercase tracking-wide text-muted-foreground">
            <Sparkles className="size-3.5 text-accent" /> AI Insight
          </p>
          <SourceBadge kind="REAL" />
        </div>
        {top ? (
          <>
            <p className="text-sm text-foreground">{top.recommendation}</p>
            <p className="mt-1 text-xs text-muted-foreground">{top.why}</p>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">No standout signal in today&apos;s real figures.</p>
        )}
      </CardContent>
    </Card>
  );
}

function RecommendationsListCard({ recs }: { recs: RecommendationFeedItem[] }) {
  if (recs.length === 0) return null;
  return (
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="p-4">
        <p className="mb-2 flex items-center gap-1.5 text-xs uppercase tracking-wide text-muted-foreground">
          <Receipt className="size-3.5" /> All Recommendations
        </p>
        <ul className="divide-y divide-border">
          {recs.slice(0, 5).map((r, i) => (
            <li key={i} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <p className="truncate text-sm text-foreground">{r.recommendation}</p>
                <p className="truncate text-xs text-muted-foreground">{r.source}</p>
              </div>
              <Badge
                variant={r.severity === "critical" || r.severity === "high" ? "danger" : r.severity === "medium" ? "warning" : "neutral"}
                className="shrink-0"
              >
                {r.severity}
              </Badge>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

export function CommandDeckGrid() {
  const summary = useDailySummary();
  const snapshots = useSnapshotHistory();
  const comparison = useDailyComparison();

  if (summary.isLoading) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {Array.from({ length: 6 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }

  if (summary.isError || !summary.data) {
    return <ErrorState description="Could not load today's real business figures." onRetry={() => summary.refetch()} />;
  }

  const s = summary.data;
  const priority = s.outstanding.data.collection_priority?.top_priority ?? [];
  const recs = s.recommendation_feed ?? [];

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <TodaysSalesCard s={s} />
        <LiveActivityCard snapshots={snapshots.data?.snapshots ?? []} s={s} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <OutstandingHealthCard s={s} comparison={comparison.data} />
        <ProfileCard s={s} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <AgingStackCard s={s} />
        <CollectionPriorityCard priority={priority} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <AutomationSafetyCard s={s} />
        <TopInsightCard top={recs[0]} />
      </div>
      <RecommendationsListCard recs={recs} />
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        <SourceBadge kind="REAL" /> Live figures, generated {formatRelativeTime(s.generated_at)}.
      </p>
    </div>
  );
}
