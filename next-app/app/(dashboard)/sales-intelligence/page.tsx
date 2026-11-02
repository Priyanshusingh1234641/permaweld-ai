"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { useAuthStore } from "@/stores/auth-store";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { CardSkeleton, ErrorState, SectionSkeleton, EmptyState } from "@/components/shared/state-views";
import { TopProductsCard } from "@/components/sales/top-products-card";
import { ProductTrendsCard } from "@/components/sales/product-trends-card";
import { PerformanceTaskDialog } from "@/components/sales/performance-task-dialog";
import { SALES_ROLES } from "@/lib/domain/roles";
import { useProductSalesIntelligence } from "@/hooks/use-sales-intelligence";
import {
  useBusinessPerformanceOverview,
  useGenerateExecutiveSummaryPdf,
  usePerformanceTasks,
  useUpdatePerformanceTask,
} from "@/hooks/use-business-performance";
import type { CustomerDriverRow, ProductDriverRow } from "@/types/business-performance";
import type { PerformanceTask, PerformanceTaskStatus } from "@/types/business-performance";
import { formatInr } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";
import { ClipboardList, FileText } from "lucide-react";

// Phase 60 — Business Performance Intelligence & Executive Decision Support.
function PdfDownloadButton() {
  const mutation = useGenerateExecutiveSummaryPdf();
  const [url, setUrl] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [url]);

  async function load() {
    setError(null);
    try {
      const { blob } = await mutation.mutateAsync();
      if (url) URL.revokeObjectURL(url);
      setUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <div className="space-y-3">
      <Button size="sm" variant="outline" onClick={load} disabled={mutation.isPending}>
        <FileText className="mr-1.5 size-3.5" />
        {mutation.isPending ? "Generating…" : "Generate Executive Summary PDF"}
      </Button>
      {error && <p className="text-xs text-danger">{error}</p>}
      {url && (
        <iframe src={url} title="Executive Business Summary PDF preview" className="h-[600px] w-full rounded-[var(--radius-control)] border border-border" />
      )}
    </div>
  );
}

function CustomerDriverTable({ rows, onCreateTask }: { rows: CustomerDriverRow[]; onCreateTask: (subject: string, ref: string, amount: number) => void }) {
  if (rows.length === 0) return <p className="text-sm text-muted-foreground">No customer-level change data available.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
            <th className="py-2 pr-3">Customer</th>
            <th className="py-2 pr-3">Previous</th>
            <th className="py-2 pr-3">Latest</th>
            <th className="py-2 pr-3">Change</th>
            <th className="py-2 pr-3">Action</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.client} className="border-b border-border/60 last:border-0">
              <td className="py-2 pr-3 font-medium text-foreground">{r.client}</td>
              <td className="py-2 pr-3 tabular-nums text-muted-foreground">{formatInr(r.revenue_previous_period)}</td>
              <td className="py-2 pr-3 tabular-nums text-foreground">{formatInr(r.revenue_latest_period)}</td>
              <td className={`py-2 pr-3 tabular-nums ${r.change_amount < 0 ? "text-danger" : "text-success"}`}>
                {formatInr(r.change_amount)} {r.change_pct !== null && `(${r.change_pct > 0 ? "+" : ""}${r.change_pct}%)`}
              </td>
              <td className="py-2 pr-3">
                <button
                  type="button"
                  className="text-xs font-medium text-primary underline-offset-2 hover:underline"
                  onClick={() => onCreateTask(r.client, `customer:${r.client}`, r.revenue_latest_period)}
                >
                  Follow up
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ProductDriverTable({ rows, onCreateTask }: { rows: ProductDriverRow[]; onCreateTask: (subject: string, ref: string, amount: number) => void }) {
  if (rows.length === 0) return <p className="text-sm text-muted-foreground">No product-level change data available.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
            <th className="py-2 pr-3">Product</th>
            <th className="py-2 pr-3">Previous</th>
            <th className="py-2 pr-3">Latest</th>
            <th className="py-2 pr-3">Change</th>
            <th className="py-2 pr-3">Trend</th>
            <th className="py-2 pr-3">Action</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.product} className="border-b border-border/60 last:border-0">
              <td className="py-2 pr-3 font-medium text-foreground">{r.product}</td>
              <td className="py-2 pr-3 tabular-nums text-muted-foreground">{formatInr(r.revenue_previous_period)}</td>
              <td className="py-2 pr-3 tabular-nums text-foreground">{formatInr(r.revenue_latest_period)}</td>
              <td className={`py-2 pr-3 tabular-nums ${r.change_amount < 0 ? "text-danger" : "text-success"}`}>{formatInr(r.change_amount)}</td>
              <td className="py-2 pr-3">
                <Badge variant={r.trend === "DECREASING" ? "danger" : r.trend === "INCREASING" ? "success" : "neutral"}>{r.trend}</Badge>
              </td>
              <td className="py-2 pr-3">
                <button
                  type="button"
                  className="text-xs font-medium text-primary underline-offset-2 hover:underline"
                  onClick={() => onCreateTask(r.product, `product:${r.product}`, r.revenue_latest_period ?? 0)}
                >
                  Follow up
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PerformanceTaskRow({ task }: { task: PerformanceTask }) {
  const update = useUpdatePerformanceTask();
  async function setStatus(status: PerformanceTaskStatus) {
    await update.mutateAsync({ taskId: task.task_id, input: { status } });
  }
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-foreground">{task.customer_name}</p>
          <p className="text-xs text-muted-foreground">
            assigned to {task.assigned_to} &middot; due {task.due_date} &middot; {task.priority}
            {task.related_amount !== null && <> &middot; {formatInr(task.related_amount)}</>}
          </p>
          {task.reason && <p className="text-xs text-muted-foreground">{task.reason}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={task.status === "COMPLETED" ? "success" : task.status === "CANCELLED" ? "danger" : "neutral"}>{task.status}</Badge>
          {task.status === "PENDING" && (
            <>
              <Button size="sm" variant="outline" onClick={() => setStatus("COMPLETED")} disabled={update.isPending}>
                Complete
              </Button>
              <Button size="sm" variant="outline" onClick={() => setStatus("POSTPONED")} disabled={update.isPending}>
                Postpone
              </Button>
            </>
          )}
        </div>
      </div>
    </li>
  );
}

function ExecutiveOverviewSection() {
  const overview = useBusinessPerformanceOverview();
  const tasks = usePerformanceTasks();
  const [taskTarget, setTaskTarget] = React.useState<{ subject: string; ref: string; amount: number } | null>(null);

  function openTaskDialog(subject: string, ref: string, amount: number) {
    setTaskTarget({ subject, ref, amount });
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Executive Business Overview</CardTitle>
          <CardDescription>md-only. Real figures composed from existing Sales, Outstanding, Stock, Quotation, and Financial modules — nothing here is a new business calculation.</CardDescription>
        </CardHeader>
        <CardContent>
          {overview.isLoading && <SectionSkeleton rows={4} />}
          {overview.isError && <ErrorState description="Could not load the Executive Business Overview." onRetry={() => overview.refetch()} />}
          {overview.data && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div>
                  <p className="text-xs text-muted-foreground">Quotations Active</p>
                  <p className="text-lg font-semibold text-foreground">{overview.data.quotation_pipeline.total_active}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Converted</p>
                  <p className="text-lg font-semibold text-foreground">{overview.data.quotation_pipeline.converted}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Customers w/ Outstanding</p>
                  <p className="text-lg font-semibold text-foreground">{overview.data.collection_status.number_of_customers_with_outstanding ?? "—"}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Gross Margin</p>
                  <p className="text-lg font-semibold text-foreground">{overview.data.gross_margin.display_value}</p>
                </div>
              </div>

              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Data Freshness</p>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(overview.data.freshness).map(([source, status]) => (
                    <Badge key={source} variant={status === "FRESH" ? "success" : status === "STALE" ? "danger" : "neutral"}>
                      {source}: {status}
                    </Badge>
                  ))}
                </div>
              </div>

              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Limitations</p>
                <ul className="list-inside list-disc space-y-1 text-xs text-muted-foreground">
                  {overview.data.limitations.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </div>

              <PdfDownloadButton />
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sales Period Comparison</CardTitle>
          <CardDescription>Latest vs. previous fiscal year, from the existing Sales Intelligence Agent.</CardDescription>
        </CardHeader>
        <CardContent>
          {overview.isLoading && <SectionSkeleton rows={2} />}
          {overview.data && overview.data.sales.status !== "AVAILABLE" && (
            <p className="text-sm italic text-muted-foreground">{overview.data.sales.reason ?? "Sales period comparison not available."}</p>
          )}
          {overview.data && overview.data.sales.status === "AVAILABLE" && overview.data.sales.revenue_comparison && (
            <div className="space-y-1 text-sm">
              <p>
                {overview.data.sales.revenue_comparison.previous_period} &rarr; {overview.data.sales.revenue_comparison.latest_period}:{" "}
                <span className="font-medium text-foreground">{formatInr(overview.data.sales.revenue_comparison.previous_revenue)}</span>
                {" → "}
                <span className="font-medium text-foreground">{formatInr(overview.data.sales.revenue_comparison.latest_revenue)}</span>{" "}
                <Badge variant={(overview.data.sales.revenue_comparison.change_pct ?? 0) >= 0 ? "success" : "danger"}>
                  {overview.data.sales.revenue_comparison.change_pct !== null ? `${overview.data.sales.revenue_comparison.change_pct}%` : "N/A"}
                </Badge>
              </p>
              {overview.data.sales.revenue_comparison.caveat && (
                <p className="text-xs italic text-muted-foreground">{overview.data.sales.revenue_comparison.caveat}</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Dashboard 3D/motion redesign — hoverLift="shadow": this card
          contains two real data tables; a 6px translateY lift would
          visibly jump table rows on hover, so it keeps a shadow-only
          hover instead of the new app-wide default. */}
      <Card hoverLift="shadow">
        <CardHeader>
          <CardTitle>What&rsquo;s Driving the Change</CardTitle>
          <CardDescription>
            Real per-customer and per-product revenue decomposition of the same period comparison above — correlation, never causation.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {overview.isLoading && <SectionSkeleton rows={3} />}
          {overview.data && overview.data.drivers.status !== "AVAILABLE" && (
            <p className="text-sm italic text-muted-foreground">{overview.data.drivers.reason ?? "Driver analysis not available."}</p>
          )}
          {overview.data && overview.data.drivers.status === "AVAILABLE" && (
            <div className="space-y-4">
              <p className="text-xs italic text-muted-foreground">{overview.data.drivers.correlation_disclaimer}</p>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Top Customer Contributors</p>
                <CustomerDriverTable rows={overview.data.drivers.top_customer_drivers ?? []} onCreateTask={openTaskDialog} />
              </div>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Top Product Contributors</p>
                <ProductDriverTable rows={overview.data.drivers.top_product_drivers ?? []} onCreateTask={openTaskDialog} />
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Performance Follow-up Tasks</CardTitle>
          <CardDescription>Internal tasks only — created from a customer/product driver above.</CardDescription>
        </CardHeader>
        <CardContent>
          {tasks.isLoading && <SectionSkeleton rows={2} />}
          {tasks.isError && <ErrorState description="Could not load performance follow-up tasks." onRetry={() => tasks.refetch()} />}
          {tasks.data && tasks.data.tasks.length === 0 && (
            <EmptyState icon={ClipboardList} title="No performance follow-up tasks yet" description="Use “Follow up” on a driver above to create one." />
          )}
          {tasks.data && tasks.data.tasks.length > 0 && (
            <ul className="space-y-2">
              {tasks.data.tasks.map((t) => (
                <PerformanceTaskRow key={t.task_id} task={t} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {taskTarget && (
        <PerformanceTaskDialog
          key={taskTarget.ref}
          subject={taskTarget.subject}
          relatedReference={taskTarget.ref}
          relatedAmount={taskTarget.amount}
          reasonHint={`Follow up on: ${taskTarget.subject}`}
          open={Boolean(taskTarget)}
          onOpenChange={(o) => !o && setTaskTarget(null)}
        />
      )}
    </>
  );
}

// Phase 12, Part 5 — Product Sales Trends, plus Smart Features Phase 4's
// already-implemented Top Products (never previously surfaced in next-app).
// Backend gate: requireRole("md","desk1") on
// server/src/routes/agentCoreTest.routes.ts's /sales route, matching
// SALES_ROLES exactly. No sales target is shown or implied anywhere on
// this page — none exists in this codebase (see
// PHASE12_DATA_AUTHORITY_REPORT.md).
export function SalesIntelligenceContent() {
  usePageHeader("Sales Intelligence", "Top-selling products, real year-over-year product trends, and the Executive Business Overview");
  const query = useProductSalesIntelligence();
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";

  if (query.isLoading) return <CardSkeleton />;
  if (query.isError || !query.data) {
    return <ErrorState description="Could not load Sales Intelligence." onRetry={() => query.refetch()} />;
  }

  return (
    // UI-match pass (app-wide rollout, batch 9) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; the md-only Executive Overview gate and every driver/task
    // mutation below are untouched.
    <div className="ai-workspace space-y-6">
      {isMd && <ExecutiveOverviewSection />}

      <Card>
        <CardHeader>
          <CardTitle>Top-Selling Products</CardTitle>
          <CardDescription>By total revenue across all recorded sales — read-only.</CardDescription>
        </CardHeader>
        <CardContent>
          <TopProductsCard data={query.data.data.top_products ?? { status: "DATA_NOT_AVAILABLE" }} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Product Sales Trends</CardTitle>
          <CardDescription>
            Year-over-year, comparing the two most recent fiscal years with enough recorded transactions to compare fairly.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ProductTrendsCard data={query.data.data.product_trends ?? { status: "DATA_NOT_AVAILABLE" }} />
        </CardContent>
      </Card>
    </div>
  );
}

export default function SalesIntelligencePage() {
  return (
    <RequireRole allow={SALES_ROLES}>
      <SalesIntelligenceContent />
    </RequireRole>
  );
}
