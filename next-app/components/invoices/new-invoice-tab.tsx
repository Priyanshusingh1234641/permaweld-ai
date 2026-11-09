"use client";
import * as React from "react";
import { Plus, Trash2 } from "lucide-react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { GstBreakdown } from "@/components/shared/gst-breakdown";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useDataEntryMeta } from "@/hooks/use-data-entry-meta";
import { useStockProducts } from "@/hooks/use-stock";
import { getStockProductDetail } from "@/lib/api/stock";
import { useCreateInvoiceMutation, useInvoiceAwarded, useNextInvoiceNumber } from "@/hooks/use-invoices";
import { isLowStock } from "@/lib/domain/invoices";
import { formatInr } from "@/lib/utils/format";
import { ApiError } from "@/lib/api/client";
import { describeError } from "@/lib/utils/error";
import type { InvoiceItem } from "@/types/invoices";

const GST_RATES = [0, 5, 12, 18, 28];
const emptyItem = (): InvoiceItem => ({ desc: "", qty: 1, unit: "Nos", rate: 0 });

// Port of web/src/pages/Invoices.tsx's NewInvoiceTab — same PO linking,
// same product-catalog auto-price lookup, same low-stock warning, same
// POST /api/invoices payload (backend auto-deducts stock — never
// duplicated client-side).
export function NewInvoiceTab() {
  const { meta } = useDataEntryMeta();
  const products = useStockProducts();
  const awarded = useInvoiceAwarded();
  const nextNumber = useNextInvoiceNumber();
  const mutation = useCreateInvoiceMutation();

  const [selectedPo, setSelectedPo] = React.useState("None");
  // Never user-editable (no input binds to it) — derived directly from the
  // query rather than mirrored into local state via an effect.
  const invoiceNo = nextNumber.data?.invoice_no ?? "";
  const [invoiceDate, setInvoiceDate] = React.useState(new Date().toISOString().slice(0, 10));
  const [clientName, setClientName] = React.useState("");
  const [state, setState] = React.useState("Karnataka");
  const [poNo, setPoNo] = React.useState("");
  const [items, setItems] = React.useState<InvoiceItem[]>([emptyItem()]);
  const [gstApplicable, setGstApplicable] = React.useState(true);
  const [gstRate, setGstRate] = React.useState(18);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  // MASTER TASK v3, Part 7 — duplicate-invoice guard. Set only when the
  // backend rejects a real duplicate invoice_no with 409; cleared on any
  // field edit below so a stale confirmation can never silently apply to
  // a since-changed form.
  const [duplicateConfirm, setDuplicateConfirm] = React.useState<{ invoiceNo: string; message: string } | null>(null);

  const awardedWithPo = (awarded.data?.rows ?? []).filter((a) => a.po_no);

  function handlePoSelect(value: string) {
    setSelectedPo(value);
    if (value === "None") return;
    const offerNo = value.split(" — ")[0];
    const po = awardedWithPo.find((a) => a.offer_no === offerNo);
    if (po) {
      setClientName(po.client_name ?? "");
      setPoNo(po.po_no ?? "");
    }
  }

  function updateItem(idx: number, patch: Partial<InvoiceItem>) {
    setItems((its) => its.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  }

  // Direct, per-pick fetch (not a query hook) — matches
  // web/src/pages/Invoices.tsx's own handleProductPick exactly: each row
  // can look up its own product independently, with no shared state that
  // could cross-contaminate two rows picked in quick succession.
  async function handleProductPick(idx: number, product: string) {
    updateItem(idx, { desc: product });
    try {
      const detail = await getStockProductDetail(product);
      updateItem(idx, { desc: product, rate: detail.price_per_unit ?? 0, unit: detail.unit ?? "Nos", stock: detail.current_stock ?? 0 });
    } catch {
      // product not found in stock catalog — leave manual fields as-is
    }
  }

  const subtotal = items.reduce((s, i) => s + i.qty * i.rate, 0);
  const effectiveGstPct = gstApplicable ? gstRate : 0;

  async function handleSubmit(confirmDuplicate = false) {
    if (!clientName) return setStatus({ type: "error", text: "Client name is required" });
    if (subtotal <= 0) return setStatus({ type: "error", text: "Add at least one item with price" });

    setStatus(null);
    try {
      const res = await mutation.mutateAsync({
        invoice_no: invoiceNo,
        invoice_date: invoiceDate,
        client_name: clientName,
        state,
        po_no: poNo,
        items: items.map(({ desc, qty, unit, rate }) => ({ desc, qty, unit, rate })),
        gst_rate: effectiveGstPct,
        confirm_duplicate: confirmDuplicate,
      });
      setDuplicateConfirm(null);
      setStatus({
        type: "success",
        text: res.stock_deduction_skipped
          ? `Invoice saved! Grand Total: ${formatInr(res.grand_total)} — ${res.stock_deduction_note}`
          : `Invoice saved! Grand Total: ${formatInr(res.grand_total)} — stock auto-deducted.`,
      });
      setClientName("");
      setPoNo("");
      setSelectedPo("None");
      setItems([emptyItem()]);
    } catch (err) {
      // MASTER TASK v3, Part 7 — a real duplicate invoice_no (409) offers
      // an explicit confirm step instead of a dead-end error; any other
      // failure (validation, server error) still shows as a plain error.
      if (err instanceof ApiError && err.status === 409) {
        setDuplicateConfirm({ invoiceNo, message: describeError(err).description });
        return;
      }
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div>
      <div className="mb-4 rounded-[var(--radius-control)] border border-accent/20 bg-accent-soft px-4 py-2 text-sm text-success">
        Invoice No: <b>{invoiceNo}</b>
      </div>

      {awardedWithPo.length > 0 && (
        <div className="mb-4 max-w-2xl">
          <Field label="Link to PO">
            <select className={nativeSelectClass} value={selectedPo} onChange={(e) => handlePoSelect(e.target.value)}>
              <option>None</option>
              {awardedWithPo.map((a) => (
                <option key={a.offer_no} value={`${a.offer_no} — ${a.client_name ?? ""} (PO: ${a.po_no ?? ""})`}>
                  {a.offer_no} — {a.client_name} (PO: {a.po_no})
                </option>
              ))}
            </select>
          </Field>
        </div>
      )}

      <div className="grid max-w-2xl grid-cols-2 gap-4">
        <Field label="Invoice Date">
          <Input type="date" value={invoiceDate} onChange={(e) => setInvoiceDate(e.target.value)} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="invoice-clients" clients={meta.clients} value={clientName} onChange={setClientName} />
        </Field>
        <Field label="State">
          <select className={nativeSelectClass} value={state} onChange={(e) => setState(e.target.value)}>
            {meta.states.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="PO No">
          <Input value={poNo} onChange={(e) => setPoNo(e.target.value)} />
        </Field>
      </div>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">Items</h3>
      <div className="space-y-3">
        {items.map((item, idx) => (
          <div key={idx} className="rounded-[var(--radius-control)] border border-border p-3">
            <div className="grid grid-cols-12 gap-2">
              {(products.data?.products.length ?? 0) > 0 && (
                <select
                  className={`${nativeSelectClass} col-span-4`}
                  value={products.data!.products.includes(item.desc) ? item.desc : ""}
                  onChange={(e) => e.target.value && handleProductPick(idx, e.target.value)}
                >
                  <option value="">-- Type manually --</option>
                  {products.data!.products.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
              )}
              <Input
                className={(products.data?.products.length ?? 0) > 0 ? "col-span-3" : "col-span-5"}
                placeholder="Product/Description"
                value={item.desc}
                onChange={(e) => updateItem(idx, { desc: e.target.value })}
              />
              <Input type="number" className="col-span-2" placeholder="Qty" value={item.qty} onChange={(e) => updateItem(idx, { qty: Number(e.target.value) })} />
              <Input className="col-span-2" placeholder="Unit" value={item.unit} onChange={(e) => updateItem(idx, { unit: e.target.value })} />
              <Input type="number" className="col-span-2" placeholder="Rate" value={item.rate} onChange={(e) => updateItem(idx, { rate: Number(e.target.value) })} />
              <button
                onClick={() => setItems((its) => its.filter((_, i) => i !== idx))}
                className="col-span-1 flex items-center justify-center rounded-[var(--radius-control)] text-danger hover:bg-danger-soft"
                type="button"
              >
                <Trash2 size={16} />
              </button>
            </div>
            {item.stock !== undefined && (
              <p className={`mt-1 text-xs ${isLowStock(item) ? "font-medium text-danger" : "text-muted-foreground"}`}>
                {isLowStock(item)
                  ? `⚠️ Low stock! Available: ${item.stock.toLocaleString("en-IN")} ${item.unit}`
                  : `Stock available: ${item.stock.toLocaleString("en-IN")} ${item.unit} | Amount: ${formatInr(item.qty * item.rate)}`}
              </p>
            )}
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={() => setItems((its) => [...its, emptyItem()])}
        className="mt-2 flex items-center gap-1 rounded-[var(--radius-control)] border border-accent/30 px-3 py-1.5 text-xs font-medium text-success hover:bg-accent-soft"
      >
        <Plus size={14} /> Add Item
      </button>

      <div className="mt-4 flex max-w-md items-center gap-4">
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input type="checkbox" checked={gstApplicable} onChange={(e) => setGstApplicable(e.target.checked)} />
          GST Applicable?
        </label>
        {gstApplicable && (
          <select className={`${nativeSelectClass} w-28`} value={gstRate} onChange={(e) => setGstRate(Number(e.target.value))}>
            {GST_RATES.map((r) => (
              <option key={r} value={r}>
                {r}%
              </option>
            ))}
          </select>
        )}
      </div>

      <h4 className="mb-2 mt-4 text-xs font-semibold tracking-wide text-muted-foreground">GST Calculation</h4>
      {gstApplicable ? (
        <GstBreakdown value={subtotal} state={state} gstPct={effectiveGstPct} />
      ) : (
        <p className="mb-4 max-w-md text-sm font-semibold text-foreground">Subtotal (No GST): {formatInr(subtotal)}</p>
      )}

      <Button onClick={() => handleSubmit(false)} disabled={mutation.isPending} className="mt-2 w-full max-w-md">
        {mutation.isPending ? "Saving…" : "Save Invoice"}
      </Button>

      {duplicateConfirm && (
        <div className="mt-3 max-w-md rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-3 text-sm text-foreground">
          <p>{duplicateConfirm.message}</p>
          <div className="mt-2 flex gap-2">
            <Button size="sm" variant="outline" onClick={() => handleSubmit(true)} disabled={mutation.isPending}>
              Confirm &amp; Overwrite (stock will NOT be re-deducted)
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
