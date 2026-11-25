"use client";
import * as React from "react";
import { Input } from "@/components/ui/input";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { useInvoices } from "@/hooks/use-invoices";
import { Receipt } from "lucide-react";

// Port of web/src/pages/Invoices.tsx's InvoiceListTab.
//
// Phase 83A — `initialSearch` (optional) seeds the search box on mount for
// the OPEN_INVOICE ui_action ("Invoice INV-1042 kholo" → lands here with
// that invoice already filtered to the top instead of the unfiltered full
// list). Mirrors past-quotations-tab.tsx's identical initialSearch pattern
// for OPEN_QUOTATION. Read once; the user's own typing after that remains
// the only source of truth.
export function InvoiceListTab({ initialSearch }: { initialSearch?: string }) {
  const { data, isLoading, isError, refetch } = useInvoices();
  const [search, setSearch] = React.useState(initialSearch ?? "");

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError) return <ErrorState description="Could not load invoices." onRetry={() => refetch()} />;

  const invoices = data?.invoices ?? [];
  if (invoices.length === 0) {
    return <EmptyState icon={Receipt} title="No invoices yet" description="Invoices created from the New Invoice tab will appear here." />;
  }

  const filtered = invoices.filter((inv) => (search ? inv.invoice_no.toLowerCase().includes(search.toLowerCase()) : true));
  const totalBilled = filtered.reduce((s, i) => s + (i.grand_total ?? 0), 0);
  const totalGst = filtered.reduce((s, i) => s + (i.gst_amount ?? 0), 0);

  return (
    <div>
      <Input placeholder="Search invoice number…" value={search} onChange={(e) => setSearch(e.target.value)} className="mb-3 max-w-sm" />
      {filtered.length === 0 ? (
        // Phase 83A — an invoice_no that no longer matches any real record
        // (stale reference, typo) must say so honestly, never silently
        // fall back to showing every invoice as if the request succeeded.
        <EmptyState icon={Receipt} title="No matching invoice" description={`No invoice matches "${search}".`} />
      ) : (
        <>
          <div className="mb-4 grid grid-cols-3 gap-3">
            <MetricCard label="Total Invoices" value={filtered.length} />
            <MetricCard label="Total Billed" value={formatInr(totalBilled)} />
            <MetricCard label="Total GST" value={formatInr(totalGst)} />
          </div>
          <div className="space-y-2">
            {filtered.map((inv) => (
              <div
                key={inv.invoice_no}
                className={`rounded-[var(--radius-control)] border p-3 text-sm ${
                  search && inv.invoice_no.toLowerCase() === search.toLowerCase() ? "border-primary bg-surface-muted" : "border-border"
                }`}
              >
                <b>{inv.invoice_no}</b> — {inv.client_name} — {formatInr(inv.grand_total)}
                <span className="ml-2 text-xs text-muted-foreground">{inv.invoice_date}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
