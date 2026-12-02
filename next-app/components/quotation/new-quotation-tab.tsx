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
import type { GenerateQuotationPayload } from "@/lib/api/quotation";
import {
  autoHsn,
  EMPTY_QUOTATION_CLIENT,
  EMPTY_QUOTATION_ITEM,
  UOM_OPTIONS,
  type EditQuote,
  type QuotationItem,
} from "@/types/quotation";

// Port of web/src/pages/Quotation.tsx's NewQuotationTab — same
// Product/Service branching, same HSN auto-fill, same P&F 2% checkbox.
//
// Two separate actions, both available on a brand-new quotation AND an
// opened-for-edit one:
//   - "Save Quotation"/"Save Changes": no PDF, status "draft". The
//     FIRST save on a new quotation allocates the real quote number
//     (same counter Generate PDF uses) and binds this session to it —
//     every save/generate after that updates that SAME entry, never a
//     new one.
//   - "Generate PDF": saves (same content rules) AND renders the PDF;
//     status becomes "final".
//
// editQuote pre-fill: rather than an effect that writes several pieces of
// state when the prop changes (flagged by react-hooks/set-state-in-effect,
// and prone to clobbering in-progress edits), the parent
// (app/(dashboard)/quotations/page.tsx) keys this component by
// editQuote?.quote_no so React remounts it with fresh lazy-initial state
// whenever a different quote is opened for editing — the state itself is
// computed once, directly from props, with no effect at all.
export function NewQuotationTab({
  defaultCategory,
  editQuote,
  onDirtyChange,
}: {
  defaultCategory: "Product" | "Service";
  editQuote: EditQuote | null;
  // Lets the parent page warn before switching away from this tab while
  // there are unsaved edits (see quotations/page.tsx's tab-change guard).
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const { meta } = useDataEntryMeta();
  const products = useStockProducts();
  const nextNumber = useNextQuoteNumber();
  const { generate, update, saveNew, saveExisting } = useQuotationMutations();

  // Once a quote_no is bound (either opened via Past Quotations, or
  // allocated by this session's own first Save/Generate), every
  // subsequent Save/Generate click in this component updates THAT exact
  // entry — never allocates another new one.
  const [boundQuoteNo, setBoundQuoteNo] = React.useState<string | null>(editQuote?.quote_no ?? null);
  // Before anything is bound, show the next-number peek (a
  // non-committing preview) so the user still sees what number they'll
  // get.
  const quoteNo = boundQuoteNo ?? nextNumber.data?.quote_no ?? "";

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

  // Unsaved-changes tracking — flips true the first time ANY tracked
  // field changes after mount, and resets to false right after a
  // successful save/generate. Deliberately one effect over every
  // tracked value instead of instrumenting each individual onChange —
  // same amount of real tracking, far less surface area to keep in sync.
  const [dirty, setDirty] = React.useState(false);
  const mountedRef = React.useRef(false);
  React.useEffect(() => {
    if (!mountedRef.current) {
      mountedRef.current = true;
      return;
    }
    setDirty(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [category, client, items, svc, addPf, termsOverride, scope]);

  React.useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);

  React.useEffect(() => {
    if (!dirty) return;
    function handler(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = "";
    }
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  function updateItem(idx: number, patch: Partial<QuotationItem>) {
    setItems((its) => its.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  }

  function handleProductPick(idx: number, product: string) {
    updateItem(idx, { product, hsn: autoHsn(product) });
  }

  function buildPayload(): GenerateQuotationPayload {
    const outItems: QuotationItem[] =
      category === "Service" ? [{ sn_no: "", product: svc.type, description: svc.type, qty: svc.qty, uom: "Service", hsn: "9987", rate: svc.rate }] : items;
    return {
      category,
      client,
      items: outItems,
      add_pf: addPf,
      terms: terms.split("\n").filter((t) => t.trim()),
      scope,
    };
  }

  async function handleSave() {
    if (!client.name) return setStatus({ type: "error", text: "Client name is required" });

    setStatus(null);
    try {
      if (boundQuoteNo) {
        await saveExisting.mutateAsync({ quoteNo: boundQuoteNo, payload: buildPayload() });
      } else {
        const result = await saveNew.mutateAsync(buildPayload());
        setBoundQuoteNo(result.quote_no);
      }
      setDirty(false);
      setStatus({ type: "success", text: "Quotation saved" });
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  async function handleGeneratePdf() {
    if (!client.name) return setStatus({ type: "error", text: "Client name is required" });
    if (subtotal <= 0) {
      return setStatus({ type: "error", text: category === "Service" ? "Enter service quantity and rate" : "Add at least one item with price" });
    }

    const payload = buildPayload();
    const wasBrandNew = !boundQuoteNo;

    setStatus(null);
    try {
      if (boundQuoteNo) {
        const { blob } = await update.mutateAsync({ quoteNo: boundQuoteNo, payload });
        downloadBlob(blob, `Quotation_${boundQuoteNo.replace(/\//g, "_")}.pdf`);
      } else {
        const { blob, quoteNo: newQuoteNo } = await generate.mutateAsync(payload);
        if (newQuoteNo) setBoundQuoteNo(newQuoteNo);
        downloadBlob(blob, `Quotation_${(newQuoteNo ?? quoteNo).replace(/\//g, "_")}.pdf`);
      }
      setDirty(false);
      setStatus({ type: "success", text: "PDF generated" });
      // A brand-new quotation that's just been issued resets to a clean
      // slate for the next one — but an edit (bound before this call)
      // never clears the screen out from under the user.
      if (wasBrandNew) {
        setClient(EMPTY_QUOTATION_CLIENT);
        setItems([{ ...EMPTY_QUOTATION_ITEM }]);
        setSvc({ type: "", qty: 1, rate: 0 });
        setBoundQuoteNo(null);
      }
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  const saving = saveNew.isPending || saveExisting.isPending;
  const generating = generate.isPending || update.isPending;

  return (
    <div>
      <div className="mb-4 flex items-center gap-4">
        <div className="rounded-[var(--radius-control)] border border-accent/20 bg-accent-soft px-4 py-2 text-sm text-success">
          {editQuote ? "Editing Quotation No:" : "Quotation No:"} <b>{quoteNo}</b>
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

      <h4 className="mb-2 mt-6 text-xs font-semibold tracking-wide text-muted-foreground">GST Calculation</h4>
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

      <div className="mt-6 flex max-w-md gap-3">
        <Button onClick={handleSave} disabled={saving || generating} variant="outline" className="flex-1">
          {saving ? "Saving…" : boundQuoteNo ? "Save Changes" : "Save Quotation"}
        </Button>
        <Button onClick={handleGeneratePdf} disabled={saving || generating} className="flex-1">
          {generating ? "Generating…" : "Generate PDF"}
        </Button>
      </div>
      <FormStatus status={status} />
    </div>
  );
}
