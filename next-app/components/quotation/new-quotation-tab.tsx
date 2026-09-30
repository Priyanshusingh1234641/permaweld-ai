"use client";
import * as React from "react";
import { Plus, Trash2 } from "lucide-react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { GstBreakdown } from "@/components/shared/gst-breakdown";
import { SmartQuotationPanel } from "@/components/quotation/smart-quotation-panel";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useDataEntryMeta } from "@/hooks/use-data-entry-meta";
import { useStockProducts } from "@/hooks/use-stock";
import { useNextQuoteNumber, useQuotationMutations } from "@/hooks/use-quotation";
import { calcQuotationTotals } from "@/lib/domain/quotation";
import { downloadBlob } from "@/lib/utils/download";
import { formatInr } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";
import {
  autoHsn,
  EMPTY_QUOTATION_CLIENT,
  EMPTY_QUOTATION_ITEM,
  UOM_OPTIONS,
  type EditQuote,
  type QuotationItem,
} from "@/types/quotation";

// Port of web/src/pages/Quotation.tsx's NewQuotationTab — same
// Product/Service branching, same HSN auto-fill, same P&F 2% checkbox,
// same PDF generate/download round-trip via POST /api/quotation/generate.
//
// editQuote pre-fill: rather than an effect that writes several pieces of
// state when the prop changes (flagged by react-hooks/set-state-in-effect,
// and prone to clobbering in-progress edits), the parent
// (app/(dashboard)/quotations/page.tsx) keys this component by
// editQuote?.quote_no so React remounts it with fresh lazy-initial state
// whenever a different quote is opened for editing — the state itself is
// computed once, directly from props, with no effect at all.
export function NewQuotationTab({ defaultCategory, editQuote }: { defaultCategory: "Product" | "Service"; editQuote: EditQuote | null }) {
  const { meta } = useDataEntryMeta();
  const products = useStockProducts();
  const nextNumber = useNextQuoteNumber();
  const { generate } = useQuotationMutations();

  // Never user-editable — derived directly from the query.
  const quoteNo = nextNumber.data?.quote_no ?? "";

  const [category, setCategory] = React.useState<"Product" | "Service">(() => (editQuote?.category as "Product" | "Service") || defaultCategory);
  const [client, setClient] = React.useState(() =>
    editQuote
      ? {
          name: editQuote.client_name ?? editQuote.client ?? "",
          address: editQuote.client_addr ?? "",
          city: editQuote.client_city ?? "",
          state: editQuote.client_state ?? "Karnataka",
          pincode: editQuote.client_pin ?? "",
          gstin: editQuote.client_gstin ?? "",
          state_code: editQuote.client_state_code ?? "",
        }
      : EMPTY_QUOTATION_CLIENT
  );
  const [items, setItems] = React.useState<QuotationItem[]>(() => (editQuote?.items && editQuote.items.length > 0 ? editQuote.items : [{ ...EMPTY_QUOTATION_ITEM }]));
  const [svc, setSvc] = React.useState({ type: "", qty: 1, rate: 0 });
  const [addPf, setAddPf] = React.useState(false);
  // null = not yet touched by the user — falls back to the fetched
  // default terms (or editQuote's terms) below, without an effect.
  const [termsOverride, setTermsOverride] = React.useState<string | null>(() => (editQuote?.terms ? editQuote.terms.join("\n") : null));
  const terms = termsOverride ?? nextNumber.data?.defaults.terms.join("\n") ?? "";
  const [scope, setScope] = React.useState(editQuote?.scope ?? "");
  const [status, setStatus] = React.useState<SaveStatus>(null);

  const isIgst = client.state.trim().toLowerCase() !== "karnataka";
  const { subtotal, subFinal } = calcQuotationTotals({ category, items, svc, addPf });

  function updateItem(idx: number, patch: Partial<QuotationItem>) {
    setItems((its) => its.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  }

  function handleProductPick(idx: number, product: string) {
    updateItem(idx, { product, hsn: autoHsn(product) });
  }

  async function handleGenerate() {
    if (!client.name) return setStatus({ type: "error", text: "Client name is required" });
    if (subtotal <= 0) {
      return setStatus({ type: "error", text: category === "Service" ? "Enter service quantity and rate" : "Add at least one item with price" });
    }

    const outItems: QuotationItem[] =
      category === "Service" ? [{ sn_no: "", product: svc.type, description: svc.type, qty: svc.qty, uom: "Service", hsn: "9987", rate: svc.rate }] : items;

    setStatus(null);
    try {
      const { blob } = await generate.mutateAsync({
        category,
        client,
        items: outItems,
        add_pf: addPf,
        terms: terms.split("\n").filter((t) => t.trim()),
        scope,
      });
      downloadBlob(blob, `Quotation_${quoteNo.replace(/\//g, "_")}.pdf`);
      setStatus({ type: "success", text: `Quotation ${quoteNo} generated and downloaded!` });
      setClient(EMPTY_QUOTATION_CLIENT);
      setItems([{ ...EMPTY_QUOTATION_ITEM }]);
      setSvc({ type: "", qty: 1, rate: 0 });
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div>
      <div className="mb-4 flex items-center gap-4">
        <div className="rounded-[var(--radius-control)] border border-accent/20 bg-accent-soft px-4 py-2 text-sm text-success">
          Quotation No: <b>{quoteNo}</b>
        </div>
        <div>
          <Field label="Category">
            <select className={nativeSelectClass} value={category} onChange={(e) => setCategory(e.target.value as "Product" | "Service")}>
              <option>Product</option>
              <option>Service</option>
            </select>
          </Field>
        </div>
      </div>

      <h3 className="font-display mb-2 text-sm font-semibold text-foreground">Customer Details</h3>
      <div className="grid max-w-3xl grid-cols-2 gap-4">
        <div className="col-span-2">
          <Field label="Company Name *">
            <ClientCombobox id="quote-clients" clients={meta.clients} value={client.name} onChange={(v) => setClient({ ...client, name: v })} />
          </Field>
        </div>
        <div className="col-span-2">
          <Field label="Address">
            <Input value={client.address} onChange={(e) => setClient({ ...client, address: e.target.value })} />
          </Field>
        </div>
        <Field label="City">
          <Input value={client.city} onChange={(e) => setClient({ ...client, city: e.target.value })} />
        </Field>
        <Field label="State *">
          <select className={nativeSelectClass} value={client.state} onChange={(e) => setClient({ ...client, state: e.target.value })}>
            {meta.states.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="Pincode">
          <Input value={client.pincode} onChange={(e) => setClient({ ...client, pincode: e.target.value })} />
        </Field>
        <Field label="Customer GSTIN">
          <Input value={client.gstin} onChange={(e) => setClient({ ...client, gstin: e.target.value })} />
        </Field>
        <Field label="State Code">
          <Input value={client.state_code} onChange={(e) => setClient({ ...client, state_code: e.target.value })} />
        </Field>
      </div>

      <p className={`mt-3 max-w-3xl rounded-[var(--radius-control)] px-3 py-1.5 text-xs ${isIgst ? "bg-warning-soft text-warning" : "bg-success-soft text-success"}`}>
        {isIgst ? "🌐 Outside Karnataka → IGST @18%" : "📍 Karnataka → CGST 9% + SGST 9%"}
      </p>

      {category === "Service" ? (
        <>
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">Service Details</h3>
          <div className="grid max-w-3xl grid-cols-3 gap-4">
            <Field label="Service Type">
              <Input placeholder="Energy Audit / AMC" value={svc.type} onChange={(e) => setSvc({ ...svc, type: e.target.value })} />
            </Field>
            <Field label="Quantity">
              <Input type="number" value={svc.qty} onChange={(e) => setSvc({ ...svc, qty: Number(e.target.value) })} />
            </Field>
            <Field label="Rate (Rs)">
              <Input type="number" value={svc.rate} onChange={(e) => setSvc({ ...svc, rate: Number(e.target.value) })} />
            </Field>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">Service Amount: {formatInr(svc.qty * svc.rate)}</p>
        </>
      ) : (
        <>
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">Items</h3>
          <div className="space-y-3">
            {items.map((item, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 rounded-[var(--radius-control)] border border-border p-3">
                <Input className="col-span-2" placeholder="Part No" value={item.sn_no} onChange={(e) => updateItem(idx, { sn_no: e.target.value })} />
                {(products.data?.products.length ?? 0) > 0 && (
                  <select
                    className={`${nativeSelectClass} col-span-2`}
                    value={products.data!.products.includes(item.product) ? item.product : ""}
                    onChange={(e) => e.target.value && handleProductPick(idx, e.target.value)}
                  >
                    <option value="">-- Type manually --</option>
                    {products.data!.products.map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                )}
                <Input
                  className="col-span-2"
                  placeholder="Product name"
                  value={item.product}
                  onChange={(e) => updateItem(idx, { product: e.target.value, hsn: item.hsn || autoHsn(e.target.value) })}
                />
                <Input className="col-span-2" placeholder="Description" value={item.description} onChange={(e) => updateItem(idx, { description: e.target.value })} />
                <Input type="number" className="col-span-1" placeholder="Qty" value={item.qty} onChange={(e) => updateItem(idx, { qty: Number(e.target.value) })} />
                <select className={`${nativeSelectClass} col-span-1`} value={item.uom} onChange={(e) => updateItem(idx, { uom: e.target.value })}>
                  {UOM_OPTIONS.map((u) => (
                    <option key={u}>{u}</option>
                  ))}
                </select>
                <Input className="col-span-1" placeholder="HSN" value={item.hsn} onChange={(e) => updateItem(idx, { hsn: e.target.value })} />
                <Input type="number" className="col-span-1" placeholder="Rate" value={item.rate} onChange={(e) => updateItem(idx, { rate: Number(e.target.value) })} />
                <div className="col-span-12 flex items-center justify-between">
                  <span className="text-xs text-muted-foreground">Amount: {formatInr(item.qty * item.rate)}</span>
                  <button
                    onClick={() => setItems((its) => its.filter((_, i) => i !== idx))}
                    className="flex items-center justify-center rounded-[var(--radius-control)] px-2 py-1 text-danger hover:bg-danger-soft"
                    type="button"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-2 flex items-center gap-4">
            <button
              type="button"
              onClick={() => setItems((its) => [...its, { ...EMPTY_QUOTATION_ITEM }])}
              className="flex items-center gap-1 rounded-[var(--radius-control)] border border-accent/30 px-3 py-1.5 text-xs font-medium text-success hover:bg-accent-soft"
            >
              <Plus size={14} /> Add Item
            </button>
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              <input type="checkbox" checked={addPf} onChange={(e) => setAddPf(e.target.checked)} />
              Add P&amp;F Charges (2%)
            </label>
          </div>
        </>
      )}

      <h4 className="mb-2 mt-6 text-xs font-semibold uppercase tracking-wide text-muted-foreground">GST Calculation</h4>
      <GstBreakdown value={subFinal} state={client.state} gstPct={18} />

      <div className="mt-4 max-w-3xl">
        <SmartQuotationPanel
          category={category}
          client={client}
          items={category === "Service" ? [] : items}
          svc={svc}
          addPf={addPf}
        />
      </div>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">Terms &amp; Conditions</h3>
      <textarea className={`${nativeSelectClass} h-auto`} rows={6} value={terms} onChange={(e) => setTermsOverride(e.target.value)} />

      <h3 className="font-display mb-2 mt-4 text-sm font-semibold text-foreground">Scope of Work / Notes</h3>
      <textarea className={`${nativeSelectClass} h-auto`} rows={3} value={scope} onChange={(e) => setScope(e.target.value)} />

      <Button onClick={handleGenerate} disabled={generate.isPending} className="mt-6 w-full max-w-md">
        {generate.isPending ? "Generating…" : "Generate PDF Quotation"}
      </Button>
      <FormStatus status={status} />
    </div>
  );
}
