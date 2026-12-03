"use client";
import * as React from "react";
import { MetricCard } from "@/components/dashboard/metric-card";
import { RecordList } from "@/components/shared/record-list";
import { LinkedRecordsPanel } from "@/components/shared/linked-records-panel";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { formatInr } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";
import { useInvoiceMeta, useInvoices, useUpdateInvoicePaymentMutation } from "@/hooks/use-invoices";
import { useAuthStore } from "@/stores/auth-store";
import { INVOICES_WRITE_ROLES } from "@/lib/domain/roles";
import { PAYMENT_STATUSES, type InvoiceRecord, type PaymentStatus } from "@/types/invoices";
import type { ListColumn } from "@/lib/domain/record-list";
import type { Role } from "@/types/auth";

// PART 5 — the Sales Invoices list on the shared RecordList (search,
// filters, sort, pagination, Excel export), with the Quotation <->
// Awarded <-> Sales chain panel and an inline payment-status update for
// whichever row is selected.
//
// Phase 83A's `initialSearch` still works: the OPEN_INVOICE ui_action
// lands here and selects that invoice directly.
export function InvoiceListTab({ initialSearch }: { initialSearch?: string }) {
  const { data, isLoading, isError, refetch } = useInvoices();
  const meta = useInvoiceMeta();
  const role = useAuthStore((s) => s.user?.role);
  const canEdit = INVOICES_WRITE_ROLES.includes(role as Role);
  const updatePayment = useUpdateInvoicePaymentMutation();

  const [selected, setSelected] = React.useState(initialSearch ?? "");
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const [payStatus, setPayStatus] = React.useState<PaymentStatus>("Unpaid");
  const [payAmount, setPayAmount] = React.useState(0);
  const [payDate, setPayDate] = React.useState("");

  const invoices = data?.invoices ?? [];
  const totalBilled = invoices.reduce((s, i) => s + (i.grand_total ?? 0), 0);
  const totalGst = invoices.reduce((s, i) => s + (i.gst_amount ?? 0), 0);
  const unpaid = invoices.filter((i) => (i.payment_status ?? "Unpaid") !== "Paid").length;

  const columns: ListColumn<InvoiceRecord>[] = React.useMemo(
    () => [
      { key: "invoice_no", label: "Invoice No", value: (i) => i.invoice_no },
      { key: "invoice_date", label: "Date", value: (i) => i.invoice_date ?? "", isDate: true },
      { key: "client_name", label: "Client", value: (i) => i.client_name ?? "", filter: "client" },
      { key: "state", label: "State", value: (i) => i.state || "-", filter: "state" },
      { key: "offer_no", label: "Offer No", value: (i) => i.offer_no || "-" },
      { key: "gst_type", label: "Tax", value: (i) => i.gst_type || "-", filter: "category" },
      { key: "gst_amount", label: "GST", value: (i) => Number(i.gst_amount) || 0, numeric: true },
      { key: "grand_total", label: "Total", value: (i) => Number(i.grand_total) || 0, numeric: true },
      { key: "payment_status", label: "Payment", value: (i) => i.payment_status ?? "Unpaid", filter: "status" },
      { key: "created_by", label: "Created By", value: (i) => String(i.created_by ?? "-") },
    ],
    []
  );

  const selectedInvoice = invoices.find((i) => i.invoice_no === selected);

  // A user-driven selection, so the payment fields are seeded in the
  // handler rather than an effect.
  function handleSelect(invoice: InvoiceRecord) {
    if (invoice.invoice_no === selected) {
      setSelected("");
      return;
    }
    setSelected(invoice.invoice_no);
    setPayStatus((invoice.payment_status as PaymentStatus) ?? "Unpaid");
    setPayAmount(Number(invoice.paid_amount) || 0);
    setPayDate(String(invoice.paid_date ?? ""));
    setStatus(null);
  }

  async function handleSavePayment() {
    if (!selectedInvoice) return;
    if (payStatus === "Partly paid" && payAmount <= 0) {
      return setStatus({ type: "error", text: "Enter how much has been paid, or set the status back to Unpaid" });
    }
    setStatus(null);
    try {
      await updatePayment.mutateAsync({
        invoiceNo: selectedInvoice.invoice_no,
        payment_status: payStatus,
        paid_amount: payAmount,
        paid_date: payDate,
      });
      setStatus({ type: "success", text: `Payment status saved as ${payStatus}.` });
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div>
      {invoices.length > 0 && (
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-4">
          <MetricCard label="Total Invoices" value={invoices.length} />
          <MetricCard label="Total Billed" value={formatInr(totalBilled)} />
          <MetricCard label="Total GST" value={formatInr(totalGst)} />
          <MetricCard label="Not Fully Paid" value={unpaid} tone={unpaid > 0 ? "warning" : "success"} />
        </div>
      )}

      <RecordList
        rows={invoices}
        columns={columns}
        isLoading={isLoading}
        isError={isError}
        onRetry={() => refetch()}
        exportName="sales_invoices"
        emptyMessage="No invoices yet. Invoices created from the New Invoice tab appear here."
        rowKey={(i) => i.invoice_no}
        onRowClick={handleSelect}
        defaultSortKey="invoice_date"
        initialSearch={initialSearch}
      />

      {selectedInvoice && (
        <div className="mt-4 rounded-[var(--radius-control)] border border-border p-4">
          <div className="mb-3">
            <p className="text-sm font-medium text-foreground">
              {selectedInvoice.invoice_no} — {selectedInvoice.client_name} — {formatInr(selectedInvoice.grand_total)}
            </p>
            {selectedInvoice.grand_total_in_words && (
              <p className="text-xs italic text-muted-foreground">{selectedInvoice.grand_total_in_words}</p>
            )}
            <p className="mt-1 text-xs text-muted-foreground">
              {selectedInvoice.gst_type === "CGST+SGST"
                ? `CGST ${formatInr(selectedInvoice.cgst_amount ?? 0)} + SGST ${formatInr(selectedInvoice.sgst_amount ?? 0)}`
                : selectedInvoice.gst_type === "IGST"
                ? `IGST ${formatInr(selectedInvoice.igst_amount ?? 0)}`
                : "No GST applied"}
              {" · Subtotal "}
              {formatInr(selectedInvoice.subtotal ?? 0)}
            </p>
          </div>

          {canEdit ? (
            <div className="mb-4 rounded-[var(--radius-control)] bg-surface-muted p-3">
              <p className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground">Update payment</p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <Field label="Status">
                  <select
                    className={nativeSelectClass}
                    value={payStatus}
                    onChange={(e) => setPayStatus(e.target.value as PaymentStatus)}
                    aria-label="Update payment status"
                  >
                    {(meta.data?.payment_statuses ?? PAYMENT_STATUSES).map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                </Field>
                {payStatus !== "Unpaid" && (
                  <>
                    <Field label="Amount Paid (Rs)">
                      <Input
                        type="number"
                        value={payAmount}
                        onChange={(e) => setPayAmount(Number(e.target.value))}
                        aria-label="Update amount paid"
                      />
                    </Field>
                    <Field label="Payment Date">
                      <Input type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} aria-label="Update payment date" />
                    </Field>
                  </>
                )}
                <div className="flex items-end">
                  <Button size="sm" onClick={handleSavePayment} disabled={updatePayment.isPending}>
                    {updatePayment.isPending ? "Saving…" : "Save payment"}
                  </Button>
                </div>
              </div>
              <FormStatus status={status} />
            </div>
          ) : (
            <p className="mb-4 text-xs text-muted-foreground">
              Payment status: {selectedInvoice.payment_status ?? "Unpaid"}. Only the Sales desk can change it.
            </p>
          )}

          {selectedInvoice.offer_no ? (
            <LinkedRecordsPanel offerNo={String(selectedInvoice.offer_no)} />
          ) : (
            <p className="text-xs text-muted-foreground">
              This invoice is not linked to an awarded order, so there is no chain to show.
            </p>
          )}
        </div>
      )}

      {!selectedInvoice && invoices.length > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          Click a row to see its tax breakdown, update its payment status, and see its linked quotation.
        </p>
      )}
    </div>
  );
}
