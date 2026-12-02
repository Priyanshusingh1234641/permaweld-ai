"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { MetricCard } from "@/components/dashboard/metric-card";
import { formatInr } from "@/lib/utils/format";
import { calcTenderTotals } from "@/lib/domain/tender";
import { emptyTender, type TenderRecord } from "@/types/tender";
import { useSavedTenders, useTenderMeta, useTenderMutations } from "@/hooks/use-tender";
import { useStockProductDetail, useStockProducts } from "@/hooks/use-stock";
import { describeError } from "@/lib/utils/error";

// Port of web/src/pages/Tender.tsx's NewTenderTab — the quotation-style
// per-offer tracker (separate from Data Entry's quick Tender Entry form).
// Same product-vs-service branching, same live stock-price lookup, same
// Save/Delete against /api/tender/saved.
export function NewTenderTab() {
  const meta = useTenderMeta();
  const saved = useSavedTenders();
  const products = useStockProducts();
  const { save, remove } = useTenderMutations();

  const [selected, setSelected] = React.useState("New");
  const [form, setForm] = React.useState<TenderRecord>(emptyTender(""));
  const [status, setStatus] = React.useState<SaveStatus>(null);

  // Offer No is a plain editable field, but should default to the
  // backend's next_offer_no until the user actually types in it — computed
  // directly (no effect) rather than seeded via a ref-guarded effect.
  const offerNo = form.offer_no || meta.data?.next_offer_no || "";

  // A user-driven select change, not async data arriving — the lookup
  // happens directly in the handler (matches the legacy page's own
  // behavior: picking "New" leaves the current form as-is; only picking an
  // existing offer re-derives it).
  function handleSelect(value: string) {
    setSelected(value);
    if (value === "New") return;
    const existing = saved.data?.rows.find((t) => t.offer_no === value);
    if (existing) setForm({ ...emptyTender(value), ...existing });
  }

  const productStock = useStockProductDetail(form.category === "Product" && form.product_type ? form.product_type : undefined);

  const qtyNum = Number(form.quantity) || 0;
  const price = productStock.data?.price_per_unit ?? 0;
  const productGross = qtyNum * price;

  const { subtotal, gstAmount, grandTotal, gstType } = calcTenderTotals(form);

  async function handleSave() {
    if (!form.client_name || form.tender_value <= 0) {
      setStatus({ type: "error", text: "Client name and tender value are required" });
      return;
    }
    setStatus(null);
    try {
      await save.mutateAsync({
        ...form,
        offer_no: offerNo,
        subtotal,
        gst_type: gstType,
        gst_amount: gstAmount,
        grand_total: grandTotal,
        // Explicit, so a NEW entry can never silently overwrite an
        // existing one that happens to share its offer number — the
        // backend refuses a duplicate on create. "New" in the dropdown
        // means create; anything else means update that exact record.
        is_update: selected !== "New",
      });
      setStatus({ type: "success", text: `Saved: ${offerNo}` });
      setSelected("New");
      setForm(emptyTender(""));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  async function handleDelete() {
    if (selected === "New") return;
    if (!window.confirm(`Delete ${selected}?`)) return;
    await remove.mutateAsync(selected);
    setSelected("New");
  }

  return (
    <div className="max-w-3xl">
      <Field label="Select or New">
        <select className={nativeSelectClass} value={selected} onChange={(e) => handleSelect(e.target.value)}>
          <option value="New">New</option>
          {(saved.data?.rows ?? []).map((t) => (
            <option key={t.offer_no} value={t.offer_no}>
              {t.offer_no}
            </option>
          ))}
        </select>
      </Field>

      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="Offer No">
          <Input value={offerNo} onChange={(e) => setForm({ ...form, offer_no: e.target.value })} />
        </Field>
        <Field label="Category">
          <select className={nativeSelectClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Date">
          <Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Client Name *">
          <Input value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
        </Field>
        <Field label="Address">
          <Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="State">
          <select className={nativeSelectClass} value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })}>
            {(meta.data?.states ?? ["Karnataka"]).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="Value (Rs) *">
          <Input type="number" step={1000} value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </Field>
        <Field label="Status">
          <select className={nativeSelectClass} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
            <option>Pending</option>
            <option>Won</option>
            <option>Lost</option>
            <option>Cancelled</option>
          </select>
        </Field>
      </div>

      {form.category === "Product" ? (
        <div className="mt-4">
          <h4 className="mb-2 text-sm font-semibold text-foreground">Product Details</h4>
          <div className="grid grid-cols-3 gap-4">
            <Field label="Product">
              <Input list="tender-products" value={form.product_type} onChange={(e) => setForm({ ...form, product_type: e.target.value })} />
              <datalist id="tender-products">
                {(products.data?.products ?? []).map((p) => (
                  <option key={p} value={p} />
                ))}
              </datalist>
            </Field>
            <Field label="Quantity">
              <Input value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
            </Field>
            <Field label="Unit">
              <Input value={productStock.data?.unit ?? form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} />
            </Field>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <MetricCard label="Stock Available" value={`${productStock.data?.current_stock ?? 0} ${productStock.data?.unit ?? ""}`} />
            <MetricCard label="Gross (Qty × Price)" value={formatInr(productGross)} tone="success" />
          </div>
        </div>
      ) : (
        <div className="mt-4">
          <h4 className="mb-2 text-sm font-semibold text-foreground">Service Details</h4>
          <div className="grid grid-cols-3 gap-4">
            <Field label="Service Type">
              <Input value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
            </Field>
            <Field label="Audit Type">
              <Input value={form.audit_type} onChange={(e) => setForm({ ...form, audit_type: e.target.value })} />
            </Field>
            <Field label="No. Audits">
              <Input value={form.no_audits} onChange={(e) => setForm({ ...form, no_audits: e.target.value })} />
            </Field>
          </div>
        </div>
      )}

      <div className="mt-4 grid max-w-md grid-cols-2 gap-2 rounded-[var(--radius-control)] border border-border bg-surface-muted p-4 text-sm">
        <span className="text-muted-foreground">Subtotal</span>
        <span className="text-right font-medium">{formatInr(subtotal)}</span>
        <span className="text-muted-foreground">GST ({gstType}, 18%)</span>
        <span className="text-right font-medium">{formatInr(gstAmount)}</span>
        <span className="font-semibold text-foreground">Grand Total</span>
        <span className="text-right font-semibold text-accent">{formatInr(grandTotal)}</span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Validity (days)">
          <Input value={form.validity} onChange={(e) => setForm({ ...form, validity: e.target.value })} />
        </Field>
        <Field label="Remarks">
          <Input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
      </div>

      <div className="mt-6 flex gap-3">
        <Button onClick={handleSave} disabled={save.isPending} className="flex-1">
          {save.isPending ? "Saving…" : "Save Tender"}
        </Button>
        {selected !== "New" && (
          <Button onClick={handleDelete} variant="destructive">
            Delete {selected}
          </Button>
        )}
      </div>
      <FormStatus status={status} />
    </div>
  );
}
