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
import { calcGst, calcQuotationTotals } from "@/lib/domain/quotation";
import { amountInWords } from "@/lib/domain/portal-totals";
import { downloadBlob } from "@/lib/utils/download";
import { formatInr } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";
import type { GenerateQuotationPayload } from "@/lib/api/quotation";
import {
  autoHsn,
  EMPTY_QUOTATION_CLIENT,
  EMPTY_QUOTATION_ITEM,
  EMPTY_SERVICE_ITEM,
  SERVICE_UOM_OPTIONS,
  UOM_OPTIONS,
  type EditQuote,
  type QuotationItem,
} from "@/types/quotation";
// Reuses the Awarded module's own "editable list" of service types
// (Mani's email, see types/tender.ts) rather than inventing a second one.
import { AUDIT_TYPE_OPTIONS } from "@/types/tender";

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
  // entry — never allocates another new one. This is the number as the
  // SERVER currently has it, i.e. the one that goes in the request URL —
  // distinct from quoteNoOverride below, which is what the user has typed
  // into the (editable) field and may not be saved yet.
  const [boundQuoteNo, setBoundQuoteNo] = React.useState<string | null>(editQuote?.quote_no ?? null);

  // Quotation number and date are both editable (2026-12-02, tender desk
  // request) — the desk enters OLD quotations too, so neither "today" nor
  // "whatever the counter says" can be forced on them.
  //
  // null = the user hasn't touched this field, so it shows the bound
  // number if there is one, else the next-number peek (non-committing —
  // see /quotation/next-number). Same null-means-untouched pattern
  // termsOverride below already uses, so no effect is needed to re-sync
  // the field when the peek finally loads.
  const [quoteNoOverride, setQuoteNoOverride] = React.useState<string | null>(editQuote?.quote_no ?? null);
  const quoteNo = quoteNoOverride ?? boundQuoteNo ?? nextNumber.data?.quote_no ?? "";
  const [quoteDateOverride, setQuoteDateOverride] = React.useState<string | null>(editQuote?.date ?? null);
  const quoteDate = quoteDateOverride ?? nextNumber.data?.today ?? "";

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
  // Service quotations (2026-12-03) moved onto this SAME items array
  // Product already used — an old single-line service quotation's one
  // stored item opens here unchanged, just now in an editable list that
  // can grow. Which empty template a brand-new line starts from depends
  // only on the category at mount time; switching category afterwards
  // never rewrites existing rows.
  const [items, setItems] = React.useState<QuotationItem[]>(() => {
    if (editQuote?.items && editQuote.items.length > 0) return editQuote.items;
    return [{ ...(category === "Service" ? EMPTY_SERVICE_ITEM : EMPTY_QUOTATION_ITEM) }];
  });
  const [addPf, setAddPf] = React.useState(false);
  // null = not yet touched by the user — falls back to the fetched
  // default terms (or editQuote's terms) below, without an effect.
  const [termsOverride, setTermsOverride] = React.useState<string | null>(() => (editQuote?.terms ? editQuote.terms.join("\n") : null));
  // Untouched (null) follows whichever default matches the CURRENT
  // category, so switching Product <-> Service before typing anything
  // into the box swaps the pre-fill; once the user types, it's theirs.
  const categoryTermsDefault = category === "Service" ? nextNumber.data?.defaults.terms_service : nextNumber.data?.defaults.terms;
  const terms = termsOverride ?? categoryTermsDefault?.join("\n") ?? "";
  const [scope, setScope] = React.useState(editQuote?.scope ?? "");
  const [status, setStatus] = React.useState<SaveStatus>(null);

  const isIgst = client.state.trim().toLowerCase() !== "karnataka";
  const { subtotal, subFinal } = calcQuotationTotals({ category, items, addPf });
  const { grandTotal } = calcGst(subFinal, client.state);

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
  }, [category, client, items, addPf, termsOverride, scope, quoteNoOverride, quoteDateOverride]);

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
    return {
      category,
      client,
      items,
      add_pf: addPf,
      terms: terms.split("\n").filter((t) => t.trim()),
      scope,
      // Only send a number the user actually typed. Echoing back an
      // untouched peek would turn it into an explicit request for THAT
      // number, which another desk may have taken since the peek loaded —
      // a pointless "already exists" conflict. Blank means "allocate the
      // next free number", which is what an untouched field means.
      // On an edit the field is seeded with the real number, so it is
      // always sent; the backend no-ops when it hasn't changed.
      quote_no: quoteNoOverride !== null ? quoteNo.trim() : "",
      quote_date: quoteDate,
    };
  }

  // A save/generate that succeeded but came back with a pattern note is
  // still a success — the quotation IS saved under the typed number.
  function reportSaved(text: string, warning: string | null | undefined) {
    setStatus(warning ? { type: "warning", text: `${text}. ${warning}` } : { type: "success", text });
  }

  async function handleSave() {
    if (!client.name) return setStatus({ type: "error", text: "Client name is required" });
    if (quoteNoOverride !== null && !quoteNo.trim()) return setStatus({ type: "error", text: "Quotation number is required" });

    setStatus(null);
    try {
      const result = boundQuoteNo
        ? await saveExisting.mutateAsync({ quoteNo: boundQuoteNo, payload: buildPayload() })
        : await saveNew.mutateAsync(buildPayload());
      // Rebind to whatever the server says the number now is — on a
      // renumber that is the NEW number, and every later Save/Generate
      // must address the entry by it, not by the one it used to have.
      setBoundQuoteNo(result.quote_no);
      setQuoteNoOverride(result.quote_no);
      setQuoteDateOverride(result.date);
      setDirty(false);
      reportSaved("Quotation saved", result.number_warning);
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  async function handleGeneratePdf() {
    if (!client.name) return setStatus({ type: "error", text: "Client name is required" });
    if (quoteNoOverride !== null && !quoteNo.trim()) return setStatus({ type: "error", text: "Quotation number is required" });
    if (subtotal <= 0) {
      return setStatus({ type: "error", text: category === "Service" ? "Add at least one service line with quantity and rate" : "Add at least one item with price" });
    }

    const payload = buildPayload();
    const wasBrandNew = !boundQuoteNo;

    setStatus(null);
    try {
      const { blob, quoteNo: savedQuoteNo, numberWarning } = boundQuoteNo
        ? await update.mutateAsync({ quoteNo: boundQuoteNo, payload })
        : await generate.mutateAsync(payload);
      // Same rebinding rule as handleSave — on an edit this is also how a
      // renumber takes effect, since the response header is the one real
      // authority on which number the entry now carries.
      const effectiveQuoteNo = savedQuoteNo ?? boundQuoteNo ?? quoteNo;
      if (savedQuoteNo) {
        setBoundQuoteNo(savedQuoteNo);
        setQuoteNoOverride(savedQuoteNo);
      }
      downloadBlob(blob, `Quotation_${effectiveQuoteNo.replace(/\//g, "_")}.pdf`);
      setDirty(false);
      reportSaved("PDF generated", numberWarning);
      // A brand-new quotation that's just been issued resets to a clean
      // slate for the next one — but an edit (bound before this call)
      // never clears the screen out from under the user.
      if (wasBrandNew) {
        setClient(EMPTY_QUOTATION_CLIENT);
        setItems([{ ...(category === "Service" ? EMPTY_SERVICE_ITEM : EMPTY_QUOTATION_ITEM) }]);
        setBoundQuoteNo(null);
        // Back to "untouched", so both fields follow the refreshed
        // next-number peek instead of holding the number just issued.
        setQuoteNoOverride(null);
        setQuoteDateOverride(null);
      }
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  const saving = saveNew.isPending || saveExisting.isPending;
  const generating = generate.isPending || update.isPending;

  return (
    <div>
      {/* Number and date are plain editable inputs, not a read-only badge
          (2026-12-02): the tender desk enters old quotations, so they must
          be able to type the real number and the real date. The number is
          pre-filled with the next free one and is checked for uniqueness
          server-side on save. */}
      <div className="mb-4 grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="Quotation No *">
          <Input
            value={quoteNo}
            onChange={(e) => setQuoteNoOverride(e.target.value)}
            placeholder={nextNumber.data?.pattern_hint ?? ""}
            aria-label="Quotation number"
          />
          <p className="mt-1 text-xs text-muted-foreground">
            {editQuote ? "Change this to renumber the quotation" : `Auto: next free number. Usual format ${nextNumber.data?.pattern_hint ?? "Q-<number>/MM/YYYY"}`}
          </p>
        </Field>
        <Field label="Quotation Date *">
          <Input type="date" value={quoteDate} onChange={(e) => setQuoteDateOverride(e.target.value)} aria-label="Quotation date" />
          <p className="mt-1 text-xs text-muted-foreground">Use the real date for an old quotation</p>
        </Field>
        <Field label="Category">
          <select className={nativeSelectClass} value={category} onChange={(e) => setCategory(e.target.value as "Product" | "Service")}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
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
          {/* Multiple service lines (2026-12-03) — same Add Item / remove
              pattern as Product, over the same `items` array, just with
              service-shaped fields: no Part No, no stock product picker,
              a "Service Type" editable list (datalist, reused from the
              Awarded module) instead, and a service unit vocabulary
              instead of KG/LITRE/etc. */}
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">Service Lines</h3>
          <div className="space-y-3">
            {items.map((item, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 rounded-[var(--radius-control)] border border-border p-3">
                <Input
                  className="col-span-3"
                  list="quote-service-types"
                  placeholder="Energy Audit / AMC"
                  value={item.product}
                  onChange={(e) => updateItem(idx, { product: e.target.value })}
                  aria-label={`Service type, line ${idx + 1}`}
                />
                <Input
                  className="col-span-4"
                  placeholder="Description"
                  value={item.description}
                  onChange={(e) => updateItem(idx, { description: e.target.value })}
                  aria-label={`Description, line ${idx + 1}`}
                />
                <Input
                  type="number"
                  className="col-span-1"
                  placeholder="Qty"
                  value={item.qty}
                  onChange={(e) => updateItem(idx, { qty: Number(e.target.value) })}
                  aria-label={`Quantity, line ${idx + 1}`}
                />
                <select
                  className={`${nativeSelectClass} col-span-2`}
                  value={item.uom}
                  onChange={(e) => updateItem(idx, { uom: e.target.value })}
                  aria-label={`Unit, line ${idx + 1}`}
                >
                  {SERVICE_UOM_OPTIONS.map((u) => (
                    <option key={u}>{u}</option>
                  ))}
                </select>
                <Input
                  type="number"
                  className="col-span-2"
                  placeholder="Rate"
                  value={item.rate}
                  onChange={(e) => updateItem(idx, { rate: Number(e.target.value) })}
                  aria-label={`Rate, line ${idx + 1}`}
                />
                <div className="col-span-12 flex items-center justify-between">
                  <span className="text-xs text-muted-foreground">Amount: {formatInr(item.qty * item.rate)}</span>
                  <button
                    onClick={() => setItems((its) => its.filter((_, i) => i !== idx))}
                    className="flex items-center justify-center rounded-[var(--radius-control)] px-2 py-1 text-danger hover:bg-danger-soft"
                    type="button"
                    aria-label={`Remove line ${idx + 1}`}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>
            ))}
          </div>
          <datalist id="quote-service-types">
            {AUDIT_TYPE_OPTIONS.map((a) => (
              <option key={a} value={a} />
            ))}
          </datalist>
          <div className="mt-2">
            <button
              type="button"
              onClick={() => setItems((its) => [...its, { ...EMPTY_SERVICE_ITEM }])}
              className="flex items-center gap-1 rounded-[var(--radius-control)] border border-accent/30 px-3 py-1.5 text-xs font-medium text-success hover:bg-accent-soft"
            >
              <Plus size={14} /> Add Item
            </button>
          </div>
          {subFinal > 0 && (
            <p className="mt-3 max-w-3xl text-xs text-muted-foreground">
              Subtotal: {formatInr(subtotal)} · Grand Total: <span className="font-medium text-foreground">{formatInr(grandTotal)}</span>
              <br />
              Amount in words: <span className="font-medium text-foreground">{amountInWords(grandTotal)}</span>
            </p>
          )}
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
        <SmartQuotationPanel category={category} client={client} items={items} addPf={addPf} />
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
