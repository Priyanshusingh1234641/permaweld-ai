"use client";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { useInvoices } from "@/hooks/use-invoices";
import { Receipt } from "lucide-react";

// Port of web/src/pages/Invoices.tsx's InvoiceListTab.
export function InvoiceListTab() {
  const { data, isLoading, isError, refetch } = useInvoices();

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError) return <ErrorState description="Could not load invoices." onRetry={() => refetch()} />;

  const invoices = data?.invoices ?? [];
  if (invoices.length === 0) {
    return <EmptyState icon={Receipt} title="No invoices yet" description="Invoices created from the New Invoice tab will appear here." />;
  }

  const totalBilled = invoices.reduce((s, i) => s + (i.grand_total ?? 0), 0);
  const totalGst = invoices.reduce((s, i) => s + (i.gst_amount ?? 0), 0);

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <MetricCard label="Total Invoices" value={invoices.length} />
        <MetricCard label="Total Billed" value={formatInr(totalBilled)} />
        <MetricCard label="Total GST" value={formatInr(totalGst)} />
      </div>
      <div className="space-y-2">
        {invoices.map((inv) => (
          <div key={inv.invoice_no} className="rounded-[var(--radius-control)] border border-border p-3 text-sm">
            <b>{inv.invoice_no}</b> — {inv.client_name} — {formatInr(inv.grand_total)}
            <span className="ml-2 text-xs text-muted-foreground">{inv.invoice_date}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
