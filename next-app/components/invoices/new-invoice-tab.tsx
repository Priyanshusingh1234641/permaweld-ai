"use client";
import * as React from "react";
import { ExternalLink, Plus, Trash2 } from "lucide-react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { AwardedPicker } from "@/components/invoices/awarded-picker";
import { useDataEntryMeta } from "@/hooks/use-data-entry-meta";
import { useStockProducts } from "@/hooks/use-stock";
import { getStockProductDetail } from "@/lib/api/stock";
import { useCreateInvoiceMutation, useInvoiceAwarded, useInvoiceMeta, useNextInvoiceNumber } from "@/hooks/use-invoices";
import { isLowStock } from "@/lib/domain/invoices";
import { computeTotals } from "@/lib/domain/portal-totals";
import { formatInr } from "@/lib/utils/format";
import { ApiError } from "@/lib/api/client";
import { describeError } from "@/lib/utils/error";
import {
  INVOICE_UNIT_OPTIONS,
  PAYMENT_STATUSES,
  emptyInvoiceItem,
  type InvoiceAwarded,
  type InvoiceItem,
  type PaymentStatus,
} from "@/types/invoices";

// Sales Invoices — Mani's 21 May 2026 email, PART 4 (reworked 2026-12-03).
//
// Replaces a screen that had: a read-only invoice number, no address, no
// state code, no GSTIN, no P.O. date, no Type of Supply, no HSN/SAC, no
// amount in words, no payment status, and a "Link to PO" dropdown that
// only listed awards which already had a P.O. number.
//
// Every figure shown here is recomputed by the backend on save — this
// calculates locally only so the totals move as the user types. Both sides
// use the same rules (lib/domain/portal-totals.ts mirrors
// agent_core/portal/gst.py, asserted against the same cases).
export function NewInvoiceTab() {
  const { meta: entryMeta } = useDataEntryMeta();
  const invoiceMeta = useInvoiceMeta();
  const products = useStockProducts();
  const awarded = useInvoiceAwarded();
  const nextNumber = useNextInvoiceNumber();
  const mutation = useCreateInvoiceMutation();

  // null = untouched, so the field follows the fetched next number until
  // the user types. Same pattern new-quotation-tab.tsx uses, which avoids
  // an effect that would clobber in-progress edits.
  const [invoiceNoOverride, setInvoiceNoOverride] = React.useState<string | null>(null);
  const invoiceNo = invoiceNoOverride ?? nextNumber.data?.invoice_no ?? "";
  const [invoiceDate, setInvoiceDate] = React.useState(() => new Date().toISOString().slice(0, 10));

  const [picked, setPicked] = React.useState<InvoiceAwarded | null>(null);
  const [clientName, setClientName] = React.useState("");
  const [address, setAddress] = React.useState("");
  const [city, setCity] = React.useState("");
  const [pincode, setPincode] = React.useState("");
  const [state, setState] = React.useState("Karnataka");
  const [gstin, setGstin] = React.useState("");
  const [poNo, setPoNo] = React.useState("");
  const [poDate, setPoDate] = React.useState("");
  const [typeOfSupply, setTypeOfSupply] = React.useState("");

  const [items, setItems] = React.useState<InvoiceItem[]>([emptyInvoiceItem()]);
  const [applyGst, setApplyGst] = React.useState(true);
  const [gstRate, setGstRate] = React.useState(18);
  const [paymentStatus, setPaymentStatus] = React.useState<PaymentStatus>("Unpaid");
  const [paidAmount, setPaidAmount] = React.useState(0);
  const [paidDate, setPaidDate] = React.useState("");

  const [status, setStatus] = React.useState<SaveStatus>(null);
  const [dirty, setDirty] = React.useState(false);
  // A real duplicate invoice_no (409) offers an explicit confirm step
  // instead of a dead-end error. Cleared on any edit so a stale
  // confirmation can never silently apply to a since-changed form.
  const [duplicateConfirm, setDuplicateConfirm] = React.useState<{ invoiceNo: string; message: string } | null>(null);

  const states = invoiceMeta.data?.states ?? entryMeta.states ?? ["Karnataka"];
  const stateCodes = invoiceMeta.data?.state_codes ?? {};
  const gstRates = invoiceMeta.data?.gst_rates ?? [0, 5, 12, 18, 28];
  // Derived, never typed — so it cannot disagree with the chosen state.
  const stateCode = stateCodes[state] ?? "";

  const totals = computeTotals(items, { state, applyGst, gstRate });

  function touched() {
    setDirty(true);
    setDuplicateConfirm(null);
  }

  // Unsaved-changes warning.
  React.useEffect(() => {
    if (!dirty) return;
    function handler(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = "";
    }
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  // A user-driven pick, so this runs in the handler rather than an effect.
  function handlePickAwarded(row: InvoiceAwarded) {
    setPicked(row);
    setClientName(row.client_name ?? "");
    setAddress(row.address ?? "");
    setCity(row.city ?? "");
    if (row.state) setState(row.state);
    setGstin(row.client_gstin ?? "");
    setPoNo(row.po_no ?? "");
    setPoDate(row.po_date ?? "");
    setTypeOfSupply(row.type_of_supply ?? "");
    setStatus(null);
    touched();
  }

  function updateItem(idx: number, patch: Partial<InvoiceItem>) {
    setItems((its) => its.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
    touched();
  }

  // Direct, per-pick fetch (not a query hook) so each row looks up its own
  // product independently, with no shared state that could
  // cross-contaminate two rows picked in quick succession.
  async function handleProductPick(idx: number, product: string) {
    updateItem(idx, { desc: product });
    try {
      const detail = await getStockProductDetail(product);
      updateItem(idx, {
        desc: product,
        rate: detail.price_per_unit ?? 0,
        unit: detail.unit ?? "Nos",
        stock: detail.current_stock ?? 0,
      });
    } catch {
      // Not in the stock catalogue — leave the manual fields alone.
    }
  }

  async function handleSubmit(confirmDuplicate = false) {
    if (!invoiceNo.trim()) return setStatus({ type: "error", text: "Invoice number is required" });
    if (!invoiceDate) return setStatus({ type: "error", text: "Invoice date is required" });
    if (!clientName.trim()) return setStatus({ type: "error", text: "Client name is required" });
    if (totals.subtotal <= 0) return setStatus({ type: "error", text: "Add at least one item with quantity and price" });
    if (paymentStatus === "Partly paid" && paidAmount <= 0) {
      return setStatus({ type: "error", text: "Enter how much has been paid, or set the status back to Unpaid" });
    }

    setStatus(null);
    try {
      const res = await mutation.mutateAsync({
        invoice_no: invoiceNo.trim(),
        invoice_date: invoiceDate,
        client_name: clientName,
        address,
        city,
        pincode,
        state,
        state_code: stateCode,
        client_gstin: gstin,
        po_no: poNo,
        po_date: poDate,
        type_of_supply: typeOfSupply,
        offer_no: picked?.offer_no ?? "",
        items: items.map(({ desc, hsn, qty, unit, rate }) => ({ desc, hsn, qty, unit, rate })),
        apply_gst: applyGst,
        gst_rate: gstRate,
        payment_status: paymentStatus,
        paid_amount: paidAmount,
        paid_date: paidDate,
        confirm_duplicate: confirmDuplicate,
      });

      setDuplicateConfirm(null);
      setDirty(false);
      const base = `Invoice ${res.invoice_no} saved. Grand Total ${formatInr(res.grand_total)} (${res.grand_total_in_words ?? ""}).`;
      // Urgent fix, 2026-12-03: this used to unconditionally say "Stock
      // was deducted automatically" — a lie once deduction is disabled by
      // default (Tally is the real source of truth; see
      // stock_deduction_gate.py). Build the note from what the backend
      // actually reports, and say nothing about stock at all when
      // deduction is off — that is the intended, quiet behaviour, not a
      // problem to flag.
      const note = res.stock_deduction_skipped
        ? ` ${res.stock_deduction_note}`
        : res.stock_deduction_applied
        ? " Stock was deducted automatically."
        : "";
      setStatus({
        type: res.gstin_warning || res.stock_deduction_skipped ? "warning" : "success",
        text: res.gstin_warning ? `${base}${note} ${res.gstin_warning}` : `${base}${note}`,
      });

      // Clean slate for the next invoice, but keep the GST settings — the
      // next invoice is usually taxed the same way.
      setPicked(null);
      setClientName("");
      setAddress("");
      setCity("");
      setPincode("");
      setGstin("");
      setPoNo("");
      setPoDate("");
      setTypeOfSupply("");
      setItems([emptyInvoiceItem()]);
      setPaymentStatus("Unpaid");
      setPaidAmount(0);
      setPaidDate("");
      setInvoiceNoOverride(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setDuplicateConfirm({ invoiceNo, message: describeError(err).description });
        return;
      }
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div>
      <h3 className="font-display mb-2 text-sm font-semibold text-foreground">1. Pick the awarded order (optional)</h3>
      <div className="max-w-3xl">
        <AwardedPicker
          rows={awarded.data?.rows ?? []}
          loading={awarded.isLoading}
          selected={picked?.offer_no ?? ""}
          onPick={handlePickAwarded}
        />
      </div>

      {picked && (
        <div className="mt-3 max-w-3xl rounded-[var(--radius-control)] border border-accent/20 bg-accent-soft p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-foreground">
              Invoicing against <b>{picked.offer_no}</b>
              {picked.invoiced_count ? ` · ${picked.invoiced_count} invoice(s) already raised` : ""}
            </span>
            <a
              href={`/quotations?quote=${encodeURIComponent(picked.offer_no)}`}
              className="inline-flex items-center gap-1 font-medium text-success underline"
            >
              View quotation <ExternalLink size={12} />
            </a>
          </div>
        </div>
      )}

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">2. Invoice details</h3>
      <div className="grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="Invoice No. *">
          <Input
            value={invoiceNo}
            onChange={(e) => {
              setInvoiceNoOverride(e.target.value);
              touched();
            }}
            aria-label="Invoice number"
          />
        </Field>
        <Field label="Invoice Date *">
          <Input
            type="date"
            value={invoiceDate}
            onChange={(e) => {
              setInvoiceDate(e.target.value);
              touched();
            }}
            aria-label="Invoice date"
          />
        </Field>
        <Field label="Type of Supply / Service">
          <Input
            value={typeOfSupply}
            onChange={(e) => {
              setTypeOfSupply(e.target.value);
              touched();
            }}
            aria-label="Type of supply or service"
          />
        </Field>
      </div>

      <div className="mt-4 grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Client Name *">
          <ClientCombobox
            id="invoice-clients"
            clients={entryMeta.clients}
            value={clientName}
            onChange={(v) => {
              setClientName(v);
              touched();
            }}
          />
        </Field>
        <Field label="Address">
          <Input
            value={address}
            onChange={(e) => {
              setAddress(e.target.value);
              touched();
            }}
            aria-label="Address"
          />
        </Field>
      </div>

      <div className="mt-4 grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-4">
        <Field label="City">
          <Input
            value={city}
            onChange={(e) => {
              setCity(e.target.value);
              touched();
            }}
            aria-label="City"
          />
        </Field>
        <Field label="Pincode">
          <Input
            value={pincode}
            onChange={(e) => {
              setPincode(e.target.value);
              touched();
            }}
            aria-label="Pincode"
          />
        </Field>
        <Field label="State *">
          <select
            className={nativeSelectClass}
            value={state}
            onChange={(e) => {
              setState(e.target.value);
              touched();
            }}
            aria-label="State"
          >
            {states.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="State Code">
          {/* Derived from the state, read-only so it cannot drift. */}
          <Input value={stateCode} readOnly aria-label="State code" className="bg-surface-muted" />
        </Field>
      </div>

      <div className="mt-4 grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="Client GSTIN">
          <Input
            value={gstin}
            onChange={(e) => {
              setGstin(e.target.value);
              touched();
            }}
            placeholder="29AADCP6488R1Z9"
            aria-label="Client GSTIN"
          />
        </Field>
        <Field label="P.O. No.">
          <Input
            value={poNo}
            onChange={(e) => {
              setPoNo(e.target.value);
              touched();
            }}
            aria-label="PO number"
          />
        </Field>
        <Field label="P.O. Date">
          <Input
            type="date"
            value={poDate}
            onChange={(e) => {
              setPoDate(e.target.value);
              touched();
            }}
            aria-label="PO date"
          />
        </Field>
      </div>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">3. Items</h3>
      <div className="space-y-3">
        {items.map((item, idx) => (
          <div key={idx} className="rounded-[var(--radius-control)] border border-border p-3">
            <div className="grid grid-cols-12 gap-2">
              {(products.data?.products.length ?? 0) > 0 && (
                <select
                  className={`${nativeSelectClass} col-span-12 sm:col-span-3`}
                  value={products.data!.products.includes(item.desc) ? item.desc : ""}
                  onChange={(e) => e.target.value && handleProductPick(idx, e.target.value)}
                  aria-label={`Pick a product for line ${idx + 1}`}
                >
                  <option value="">-- Type manually --</option>
                  {products.data!.products.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
              )}
              <Input
                className="col-span-12 sm:col-span-3"
                placeholder="Description"
                value={item.desc}
                onChange={(e) => updateItem(idx, { desc: e.target.value })}
                aria-label={`Description for line ${idx + 1}`}
              />
              <Input
                className="col-span-6 sm:col-span-2"
                placeholder="HSN/SAC"
                value={item.hsn ?? ""}
                onChange={(e) => updateItem(idx, { hsn: e.target.value })}
                aria-label={`HSN or SAC for line ${idx + 1}`}
              />
              <Input
                type="number"
                className="col-span-3 sm:col-span-1"
                placeholder="Qty"
                value={item.qty}
                onChange={(e) => updateItem(idx, { qty: Number(e.target.value) })}
                aria-label={`Quantity for line ${idx + 1}`}
              />
              <select
                className={`${nativeSelectClass} col-span-3 sm:col-span-1`}
                value={item.unit}
                onChange={(e) => updateItem(idx, { unit: e.target.value })}
                aria-label={`Unit for line ${idx + 1}`}
              >
                {INVOICE_UNIT_OPTIONS.map((u) => (
                  <option key={u}>{u}</option>
                ))}
              </select>
              <Input
                type="number"
                className="col-span-6 sm:col-span-1"
                placeholder="Price"
                value={item.rate}
                onChange={(e) => updateItem(idx, { rate: Number(e.target.value) })}
                aria-label={`Per unit price for line ${idx + 1}`}
              />
              <button
                onClick={() => {
                  setItems((its) => (its.length > 1 ? its.filter((_, i) => i !== idx) : its));
                  touched();
                }}
                className="col-span-6 flex items-center justify-center rounded-[var(--radius-control)] text-danger hover:bg-danger-soft sm:col-span-1"
                type="button"
                aria-label={`Remove line ${idx + 1}`}
              >
                <Trash2 size={16} />
              </button>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              <span data-testid={`line-total-${idx}`}>Total: {formatInr(totals.lineTotals[idx] ?? 0)}</span>
              {item.stock !== undefined && (
                <span className={isLowStock(item) ? "ml-3 font-medium text-danger" : "ml-3"}>
                  {isLowStock(item)
                    ? `Low stock! Available: ${item.stock.toLocaleString("en-IN")} ${item.unit}`
                    : `Stock available: ${item.stock.toLocaleString("en-IN")} ${item.unit}`}
                </span>
              )}
            </p>
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={() => {
          setItems((its) => [...its, emptyInvoiceItem()]);
          touched();
        }}
        className="mt-2 flex items-center gap-1 rounded-[var(--radius-control)] border border-accent/30 px-3 py-1.5 text-xs font-medium text-success hover:bg-accent-soft"
      >
        <Plus size={14} /> Add Item
      </button>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">4. GST</h3>
      <div className="flex max-w-3xl flex-wrap items-center gap-4">
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input
            type="checkbox"
            checked={applyGst}
            onChange={(e) => {
              setApplyGst(e.target.checked);
              touched();
            }}
            aria-label="Apply GST"
          />
          Apply GST
        </label>
        {applyGst && (
          <select
            className={`${nativeSelectClass} w-28`}
            value={gstRate}
            onChange={(e) => {
              setGstRate(Number(e.target.value));
              touched();
            }}
            aria-label="GST rate"
          >
            {gstRates.map((r) => (
              <option key={r} value={r}>
                {r}%
              </option>
            ))}
          </select>
        )}
        <span className="text-xs text-muted-foreground">
          {!applyGst
            ? "No tax will be charged on this invoice."
            : totals.gstType === "CGST+SGST"
            ? `Karnataka billing — CGST ${totals.cgstRate}% + SGST ${totals.sgstRate}%`
            : `Outside Karnataka — IGST ${totals.igstRate}%`}
        </span>
      </div>

      <div className="mt-4 grid max-w-md grid-cols-2 gap-y-1 rounded-[var(--radius-control)] border border-border bg-surface-muted p-4 text-sm">
        <span className="text-muted-foreground">Subtotal</span>
        <span className="text-right font-medium" data-testid="subtotal">
          {formatInr(totals.subtotal)}
        </span>
        {totals.gstType === "CGST+SGST" && (
          <>
            <span className="text-muted-foreground">CGST {totals.cgstRate}%</span>
            <span className="text-right font-medium" data-testid="cgst">
              {formatInr(totals.cgstAmount)}
            </span>
            <span className="text-muted-foreground">SGST {totals.sgstRate}%</span>
            <span className="text-right font-medium" data-testid="sgst">
              {formatInr(totals.sgstAmount)}
            </span>
          </>
        )}
        {totals.gstType === "IGST" && (
          <>
            <span className="text-muted-foreground">IGST {totals.igstRate}%</span>
            <span className="text-right font-medium" data-testid="igst">
              {formatInr(totals.igstAmount)}
            </span>
          </>
        )}
        <span className="text-muted-foreground">GST Amount</span>
        <span className="text-right font-medium" data-testid="gst-amount">
          {formatInr(totals.gstAmount)}
        </span>
        <span className="mt-1 border-t border-border pt-1 font-semibold text-foreground">Grand Total</span>
        <span className="mt-1 border-t border-border pt-1 text-right font-semibold text-accent" data-testid="grand-total">
          {formatInr(totals.grandTotal)}
        </span>
        <span className="col-span-2 mt-2 text-xs italic text-muted-foreground" data-testid="grand-total-words">
          {totals.grandTotalInWords}
        </span>
      </div>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">5. Payment</h3>
      <div className="grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="Payment Status">
          <select
            className={nativeSelectClass}
            value={paymentStatus}
            onChange={(e) => {
              setPaymentStatus(e.target.value as PaymentStatus);
              touched();
            }}
            aria-label="Payment status"
          >
            {(invoiceMeta.data?.payment_statuses ?? PAYMENT_STATUSES).map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </Field>
        {paymentStatus !== "Unpaid" && (
          <>
            <Field label="Amount Paid (Rs)">
              <Input
                type="number"
                value={paidAmount}
                onChange={(e) => {
                  setPaidAmount(Number(e.target.value));
                  touched();
                }}
                aria-label="Amount paid"
              />
            </Field>
            <Field label="Payment Date">
              <Input
                type="date"
                value={paidDate}
                onChange={(e) => {
                  setPaidDate(e.target.value);
                  touched();
                }}
                aria-label="Payment date"
              />
            </Field>
          </>
        )}
      </div>

      <Button onClick={() => handleSubmit(false)} disabled={mutation.isPending} className="mt-6 w-full max-w-md">
        {mutation.isPending ? "Saving…" : "Save Invoice"}
      </Button>

      {duplicateConfirm && (
        <div className="mt-3 max-w-md rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-3 text-sm text-foreground">
          <p>{duplicateConfirm.message}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => handleSubmit(true)} disabled={mutation.isPending}>
              Confirm &amp; Overwrite (stock will NOT be deducted again)
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setDuplicateConfirm(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      <FormStatus status={status} />
    </div>
  );
}
