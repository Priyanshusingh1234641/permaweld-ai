"use client";
import * as React from "react";
import { Field, nativeSelectClass } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { downloadBlob } from "@/lib/utils/download";
import { useInvoices } from "@/hooks/use-invoices";
import type { InvoiceItem, InvoiceRecord } from "@/types/invoices";
import { Receipt } from "lucide-react";

// Port of web/src/pages/Invoices.tsx's PrintInvoiceTab — same
// client-rendered print/preview HTML the legacy page builds (no separate
// PDF service call here; the real invoice PDF path is the one Quotation
// already uses via the backend). Kept as an .html download exactly like
// the legacy component, not upgraded to a fabricated new PDF pipeline.
function buildHtml(inv: InvoiceRecord): string {
  const itemsHtml = (inv.items ?? [])
    .map(
      (it: InvoiceItem, j: number) =>
        `<tr><td>${j + 1}</td><td>${it.desc}</td><td>${it.qty}</td><td>${it.unit}</td><td>Rs ${it.rate.toLocaleString("en-IN")}</td><td>Rs ${(it.qty * it.rate).toLocaleString("en-IN")}</td></tr>`
    )
    .join("");
  return `<html><head><style>body{font-family:Arial;margin:40px;}h1{color:#052e16;border-bottom:3px solid #16a34a;padding-bottom:10px;}table{width:100%;border-collapse:collapse;}th{background:#052e16;color:white;padding:8px;}td{padding:7px;border-bottom:1px solid #e5e7eb;}.total{font-size:1.3rem;font-weight:bold;color:#052e16;text-align:right;}</style></head><body>
    <h1>PERMAWELD PVT LTD — TAX INVOICE</h1>
    <p><b>Invoice:</b> ${inv.invoice_no} | <b>Date:</b> ${inv.invoice_date} | <b>PO:</b> ${inv.po_no ?? ""}</p>
    <p><b>Client:</b> ${inv.client_name} | <b>State:</b> ${inv.state ?? ""}</p>
    <table><tr><th>#</th><th>Description</th><th>Qty</th><th>Unit</th><th>Rate</th><th>Amount</th></tr>${itemsHtml}</table>
    <br><p>Subtotal: Rs ${(inv.subtotal ?? 0).toLocaleString("en-IN")} | GST (${inv.gst_type ?? ""}): Rs ${(inv.gst_amount ?? 0).toLocaleString("en-IN")}</p>
    <p class="total">GRAND TOTAL: Rs ${(inv.grand_total ?? 0).toLocaleString("en-IN")}</p></body></html>`;
}

export function PrintInvoiceTab() {
  const { data, isLoading, isError, refetch } = useInvoices();
  // null = user hasn't picked one — defaults to the first invoice once
  // data arrives, without a setState-in-effect just to seed it once.
  const [selectedOverride, setSelectedOverride] = React.useState<string | null>(null);

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError) return <ErrorState description="Could not load invoices." onRetry={() => refetch()} />;

  const invoices = data?.invoices ?? [];
  if (invoices.length === 0) {
    return <EmptyState icon={Receipt} title="No invoices yet" description="Create an invoice first to preview and print it here." />;
  }

  const selected = selectedOverride ?? invoices[0].invoice_no;
  const inv = invoices.find((i) => i.invoice_no === selected);

  return (
    <div>
      <div className="mb-4 max-w-md">
        <Field label="Select Invoice">
          <select className={nativeSelectClass} value={selected} onChange={(e) => setSelectedOverride(e.target.value)}>
            {invoices.map((i) => (
              <option key={i.invoice_no} value={i.invoice_no}>
                {i.invoice_no}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {inv && (
        <>
          <div className="mb-3 max-w-3xl overflow-x-auto rounded-[var(--radius-control)] border border-border bg-surface shadow-sm">
            <iframe title="invoice-preview" className="h-[500px] w-full" srcDoc={buildHtml(inv)} />
          </div>
          <Button
            onClick={() => downloadBlob(new Blob([buildHtml(inv)], { type: "text/html" }), `Invoice_${inv.invoice_no}.html`)}
          >
            Download Invoice
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">💡 Open → Ctrl+P → Save as PDF</p>
        </>
      )}
    </div>
  );
}
