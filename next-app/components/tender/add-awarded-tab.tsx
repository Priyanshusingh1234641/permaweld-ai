"use client";
import * as React from "react";
import { ExternalLink } from "lucide-react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { OfferPicker } from "@/components/tender/offer-picker";
import { useAwardedTenders, useOfferOptions, useTenderMeta, useTenderMutations } from "@/hooks/use-tender";
import { useAuthStore } from "@/stores/auth-store";
import { describeError } from "@/lib/utils/error";
import { formatInr } from "@/lib/utils/format";
import {
  AUDIT_TYPE_OPTIONS,
  AWARDED_UNIT_OPTIONS,
  EMPTY_AWARDED,
  EMPTY_AWARDED_ITEM,
  type AwardedLineItem,
  type AwardedRecord,
} from "@/types/tender";
import type { OfferOption } from "@/lib/api/tender";

// Mani's 21 May email, Awarded module. Replaces the old AddAwardedTab,
// which could only pick from a truncated native <select> of tenders, had
// no Product fields at all, no state, no "View quotation" link, and no
// guard against awarding the same offer twice.
// Awarded-edit bug, 2026-12-14 (Mani). The same form now also EDITS an
// existing entry, rather than a second near-identical component that
// would drift from this one. `editing` is the record being corrected;
// undefined means the ordinary "add" mode and the component behaves
// exactly as before.
export function AddAwardedTab({ editing, onDone }: { editing?: AwardedRecord; onDone?: () => void } = {}) {
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";
  const meta = useTenderMeta();
  const offers = useOfferOptions();
  const awarded = useAwardedTenders();
  const { award, editAward } = useTenderMutations();
  const isEditing = Boolean(editing);

  const [picked, setPicked] = React.useState<OfferOption | null>(null);
  const [form, setForm] = React.useState<AwardedRecord>(
    // A stored record predates `items`, so normalise it here rather than
    // letting every read below guard for undefined.
    editing ? { ...EMPTY_AWARDED, ...editing, items: editing.items ?? [] } : EMPTY_AWARDED
  );
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const [dirty, setDirty] = React.useState(false);
  // True once an edit has saved, so the secondary button stops saying
  // "Cancel" (there is nothing left to cancel) and offers the way back.
  const [savedEdit, setSavedEdit] = React.useState(false);

  const stateCodes = meta.data?.state_codes ?? {};

  function patch(changes: Partial<AwardedRecord>) {
    setForm((f) => ({ ...f, ...changes }));
    setDirty(true);
  }

  // State Code is derived, never typed (Mani's email). Kept read-only so
  // it can't drift from the selected state.
  function pickState(state: string) {
    patch({ state, state_code: stateCodes[state] ?? "" });
  }

  // A user-driven pick, not async data arriving — so this runs in the
  // handler rather than an effect, matching how the rest of these forms
  // avoid react-hooks/set-state-in-effect.
  function handlePick(option: OfferOption) {
    setPicked(option);
    setStatus(null);
    const items = (option.items ?? []).map((item, i) => ({ ...item, sn_no: item.sn_no || i + 1 }));
    const isServicePick = option.category === "Service";
    const first = items[0];
    setForm((f) => ({
      ...f,
      offer_no: option.offer_no,
      // Auto-selected from the linked quotation, still changeable.
      category: isServicePick ? "Service" : "Product",
      client_name: option.client_name,
      address: option.address,
      state: option.state || f.state,
      state_code: stateCodes[option.state] ?? f.state_code,
      awarded_value: option.value || f.awarded_value,
      // Awarded-autofill bug, 2026-12-14 (Mani). EVERY line of the
      // quotation now comes across, for both categories - this used to
      // fill header fields only, so a 3-line service award arrived
      // completely blank below "Award details".
      items,
      // The pre-existing single-line fields are filled from the FIRST
      // line so every existing reader (the Awarded list, invoices, the
      // PDF) keeps seeing what it always did. They are a summary of line
      // 1, not the whole award - `items` is the whole award.
      ...(first
        ? isServicePick
          ? {
              type_of_audit: first.product || f.type_of_audit,
              no_of_audits: first.qty || f.no_of_audits,
              service_type: first.product || f.service_type,
            }
          : {
              product_type: first.product || f.product_type,
              quantity: first.qty || f.quantity,
              unit: first.uom || f.unit,
            }
        : {}),
    }));
    setDirty(true);
  }

  // --- line items -------------------------------------------------
  function patchItem(index: number, changes: Partial<AwardedLineItem>) {
    setForm((f) => ({
      ...f,
      items: f.items.map((item, i) => (i === index ? { ...item, ...changes } : item)),
    }));
    setDirty(true);
  }

  function addItem() {
    setForm((f) => ({ ...f, items: [...f.items, { ...EMPTY_AWARDED_ITEM, sn_no: f.items.length + 1 }] }));
    setDirty(true);
  }

  function removeItem(index: number) {
    setForm((f) => ({
      ...f,
      // Renumber so the serial numbers stay 1..n after a removal.
      items: f.items.filter((_, i) => i !== index).map((item, i) => ({ ...item, sn_no: i + 1 })),
    }));
    setDirty(true);
  }

  // Unsaved-changes warning (PART 5). Only while there is something to lose.
  React.useEffect(() => {
    if (!dirty) return;
    function handler(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = "";
    }
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  const alreadyAwarded = Boolean(
    picked?.already_awarded || (awarded.data?.rows ?? []).some((r) => r.offer_no === form.offer_no)
  );
  const isService = form.category === "Service";

  // The standard units, plus whatever this award actually holds. A unit
  // autofilled from a service quotation ("Per Valve") is not one of the
  // six, and a <select> cannot display a value it has no option for.
  const unitOptions = React.useMemo(
    () => (form.unit && !AWARDED_UNIT_OPTIONS.includes(form.unit) ? [...AWARDED_UNIT_OPTIONS, form.unit] : AWARDED_UNIT_OPTIONS),
    [form.unit]
  );

  async function handleSave(confirmReplace = false) {
    if (!form.offer_no) return setStatus({ type: "error", text: "Please pick an offer number first" });
    if (!form.client_name.trim()) return setStatus({ type: "error", text: "Client name is required" });
    if (!Number(form.awarded_value)) return setStatus({ type: "error", text: "Awarded value is required" });
    if (!form.po_date) return setStatus({ type: "error", text: "Award / P.O. date is required" });

    setStatus(null);

    if (isEditing) {
      try {
        await editAward.mutateAsync({ offerNo: editing!.offer_no, data: form });
        setDirty(false);
        setSavedEdit(true);
        // Deliberately NOT returning to the list here. onDone() unmounts
        // this form, which would take the confirmation with it — the
        // user would see the edit vanish with no word that it saved.
        // The secondary button becomes "Back to list" instead, so
        // leaving is a decision rather than something that just happens.
        setStatus({ type: "success", text: "Awarded entry updated. The change is recorded in the audit log." });
      } catch (err) {
        setStatus({ type: "error", text: describeError(err).description });
      }
      return;
    }

    try {
      const result = await award.mutateAsync({ ...form, confirm_replace: confirmReplace });
      setDirty(false);
      // Say what actually happened to the linked quotation rather than
      // claiming a link that may not exist.
      const linked = result.linked_status_updated ?? [];
      const linkNote = linked.length
        ? ` The linked ${linked.join(" and ")} is now marked Awarded.`
        : " Note: no matching quotation or tender was found for this number, so no status was changed.";
      setStatus({
        type: linked.length ? "success" : "warning",
        text: `${result.replaced ? "Awarded entry replaced" : "Awarded entry saved"}.${linkNote}`,
      });
      if (!result.replaced) {
        setPicked(null);
        setForm(EMPTY_AWARDED);
      }
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div className="max-w-3xl">
      {isEditing ? (
        <div className="mb-4 rounded-[var(--radius-control)] border border-accent/20 bg-accent-soft p-3 text-xs text-foreground">
          Editing awarded entry <b>{form.offer_no}</b>. The offer number identifies this record and its
          links to the quotation and any invoices, so it cannot be changed here.
        </div>
      ) : (
        <>
          <h3 className="font-display mb-2 text-sm font-semibold text-foreground">1. Pick the quotation or tender</h3>
          <OfferPicker
            options={offers.data?.options ?? []}
            loading={offers.isLoading}
            selected={form.offer_no}
            onPick={handlePick}
          />
        </>
      )}

      {picked && !isEditing && (
        <div className="mt-3 rounded-[var(--radius-control)] border border-accent/20 bg-accent-soft p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-foreground">
              <b>{picked.offer_no}</b> · {picked.client_name || "No client name"} · {picked.date} ·{" "}
              {formatInr(picked.value)}
            </span>
            {picked.source === "quotation" ? (
              <a
                href={`/quotations?quote=${encodeURIComponent(picked.offer_no)}`}
                className="inline-flex items-center gap-1 font-medium text-success underline"
              >
                View quotation <ExternalLink size={12} />
              </a>
            ) : (
              <a href="/tender" className="inline-flex items-center gap-1 font-medium text-success underline">
                View tender <ExternalLink size={12} />
              </a>
            )}
          </div>
        </div>
      )}

      {alreadyAwarded && !isEditing && (
        <p className="mt-3 rounded-[var(--radius-control)] bg-warning-soft px-3 py-2 text-xs text-warning" role="alert">
          This offer number already has an awarded entry.{" "}
          {isMd
            ? "As MD you can replace it — use the Replace button below."
            : "Only MD can replace an existing awarded entry."}
        </p>
      )}

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">2. Award details</h3>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="Category *">
          {/* aria-label because the shared Field renders a <label> that is
              not associated with its control (pre-existing gap) — without
              it this select is unreachable by name for screen readers. */}
          <select
            className={nativeSelectClass}
            value={form.category}
            onChange={(e) => patch({ category: e.target.value })}
            aria-label="Category"
          >
            <option>Product</option>
            <option>Service</option>
          </select>
          {/* Follow-up to the autofill fix, 2026-12-14. "Auto-selects
              from the quotation" is only true when the quotation says;
              when it does not, Product is a fallback and the desk is the
              one who knows. Saying so is the difference between a
              reading and a guess presented as one. */}
          {picked && picked.category_stated === false && (
            <p className="mt-1 text-xs text-warning">
              {picked.offer_no} does not record a category — Product is a default here, not a reading. Please confirm.
            </p>
          )}
        </Field>
        <Field label="Offer No. *">
          <Input
            value={form.offer_no}
            onChange={(e) => patch({ offer_no: e.target.value })}
            readOnly={isEditing}
            className={isEditing ? "bg-surface-muted" : undefined}
            aria-label="Offer number"
          />
        </Field>
        <Field label="Awarded Value (Rs) *">
          <Input
            type="number"
            step={1000}
            value={form.awarded_value}
            onChange={(e) => patch({ awarded_value: Number(e.target.value) })}
            aria-label="Awarded value"
          />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Client Name *">
          <Input value={form.client_name} onChange={(e) => patch({ client_name: e.target.value })} aria-label="Client name" />
        </Field>
        <Field label="Address">
          <Input value={form.address} onChange={(e) => patch({ address: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-4">
        <Field label="State" className="sm:col-span-2">
          <select className={nativeSelectClass} value={form.state} onChange={(e) => pickState(e.target.value)}>
            {(meta.data?.states ?? ["Karnataka"]).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="State Code">
          {/* Derived from the state — read-only so it cannot drift. */}
          <Input value={form.state_code} readOnly aria-label="State code" className="bg-surface-muted" />
        </Field>
        <Field label="P.O. No.">
          <Input value={form.po_no} onChange={(e) => patch({ po_no: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Award / P.O. Date *">
          <Input type="date" value={form.po_date} onChange={(e) => patch({ po_date: e.target.value })} aria-label="Award or PO date" />
        </Field>
        {!isService && (
          <Field label="Delivery Date">
            <Input type="date" value={form.delivery_date} onChange={(e) => patch({ delivery_date: e.target.value })} aria-label="Delivery date" />
          </Field>
        )}
      </div>

      {isService ? (
        <>
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">3. Service details</h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Field label="Type of Audit">
              {/* Editable list, per Mani's email — a typed value is accepted too. */}
              <Input
                list="awarded-audit-types"
                value={form.type_of_audit}
                onChange={(e) => patch({ type_of_audit: e.target.value })}
                aria-label="Type of audit"
              />
              <datalist id="awarded-audit-types">
                {AUDIT_TYPE_OPTIONS.map((a) => (
                  <option key={a} value={a} />
                ))}
              </datalist>
            </Field>
            <Field label="No. of Audits">
              <Input value={form.no_of_audits} onChange={(e) => patch({ no_of_audits: e.target.value })} aria-label="Number of audits" />
            </Field>
            <Field label="Frequency">
              <Input value={form.frequency} onChange={(e) => patch({ frequency: e.target.value })} />
            </Field>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Validity From">
              <Input type="date" value={form.validity_from} onChange={(e) => patch({ validity_from: e.target.value })} aria-label="Validity from" />
            </Field>
            <Field label="Validity To">
              <Input type="date" value={form.validity_to} onChange={(e) => patch({ validity_to: e.target.value })} aria-label="Validity to" />
            </Field>
          </div>
        </>
      ) : (
        <>
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">3. Product details</h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Field label="Type of Product">
              <Input value={form.product_type} onChange={(e) => patch({ product_type: e.target.value })} aria-label="Type of product" />
            </Field>
            <Field label="Quantity">
              <Input value={form.quantity} onChange={(e) => patch({ quantity: e.target.value })} aria-label="Quantity" />
            </Field>
            <Field label="Unit">
              {/* Follow-up to the autofill fix, 2026-12-14. Two things a
                  plain closed <select> over AWARDED_UNIT_OPTIONS got
                  wrong, both visible in Mani's Q-007 screenshot:

                  1. With no blank option, an empty form.unit rendered as
                     the FIRST option - "KG" - so a quotation that states
                     no unit looked like one that states KG. The empty
                     option makes "not stated" showable.
                  2. A real service unit ("Per Valve", "Per Day", "Lump
                     Sum", "Per Point" - all present in the live quote
                     log) is not in that list, so autofilling one left
                     the box showing KG while the state held the real
                     value. unitOptions below adds whatever the
                     quotation actually said, so the box can never
                     display a unit the award does not hold. */}
              <select className={nativeSelectClass} value={form.unit} onChange={(e) => patch({ unit: e.target.value })} aria-label="Unit">
                <option value="">(not stated)</option>
                {unitOptions.map((u) => (
                  <option key={u}>{u}</option>
                ))}
              </select>
            </Field>
          </div>
        </>
      )}

      {/* Awarded-autofill bug, 2026-12-14 (Mani). Every line of the
          quotation, for both categories. Before this the award could
          hold ONE line's worth of detail in the boxes above, which
          cannot represent a quotation with several lines - and real
          service quotations routinely have them. The boxes above stay
          as a summary of line 1 so nothing downstream changes. */}
      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">
        {isService ? "3b. Service line items" : "3b. Product line items"}
      </h3>
      {form.items.length === 0 ? (
        <p className="rounded-[var(--radius-control)] bg-surface-muted px-3 py-2 text-xs text-muted-foreground">
          No line items. Picking a quotation above fills these in automatically; you can also add them by hand.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[46rem] text-xs">
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th className="py-1 pr-2 font-medium">#</th>
                <th className="py-1 pr-2 font-medium">{isService ? "Service type" : "Product"}</th>
                <th className="py-1 pr-2 font-medium">Description</th>
                <th className="py-1 pr-2 font-medium">{isService ? "SAC" : "HSN"}</th>
                <th className="py-1 pr-2 font-medium">Qty</th>
                <th className="py-1 pr-2 font-medium">Unit</th>
                <th className="py-1 pr-2 font-medium">Rate</th>
                <th className="py-1 pr-2 font-medium">Amount</th>
                <th className="py-1 font-medium" />
              </tr>
            </thead>
            <tbody>
              {form.items.map((item, i) => (
                <tr key={i} className="border-b border-border/50">
                  <td className="py-1 pr-2 text-muted-foreground">{item.sn_no}</td>
                  <td className="py-1 pr-2">
                    <Input
                      value={item.product}
                      list={isService ? "awarded-audit-types" : undefined}
                      onChange={(e) => patchItem(i, { product: e.target.value })}
                      aria-label={`${isService ? "Service type" : "Product"} for line ${i + 1}`}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <Input
                      value={item.description}
                      onChange={(e) => patchItem(i, { description: e.target.value })}
                      aria-label={`Description for line ${i + 1}`}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <Input
                      value={item.hsn_sac}
                      onChange={(e) => patchItem(i, { hsn_sac: e.target.value })}
                      aria-label={`${isService ? "SAC" : "HSN"} code for line ${i + 1}`}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <Input
                      value={item.qty}
                      onChange={(e) => patchItem(i, { qty: e.target.value })}
                      aria-label={`Quantity for line ${i + 1}`}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <Input
                      value={item.uom}
                      onChange={(e) => patchItem(i, { uom: e.target.value })}
                      aria-label={`Unit for line ${i + 1}`}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <Input
                      value={item.rate}
                      onChange={(e) => patchItem(i, { rate: e.target.value })}
                      aria-label={`Rate for line ${i + 1}`}
                    />
                  </td>
                  {/* Shown, never re-derived here: the figure comes from
                      the quotation so the award cannot disagree with it. */}
                  <td className="py-1 pr-2 whitespace-nowrap text-muted-foreground">
                    {typeof item.amount === "number" ? formatInr(item.amount) : "-"}
                  </td>
                  <td className="py-1">
                    <button
                      type="button"
                      onClick={() => removeItem(i)}
                      className="text-xs font-medium text-danger underline"
                      aria-label={`Remove line ${i + 1}`}
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Button type="button" variant="outline" onClick={addItem} className="mt-2 text-xs">
        + Add line
      </Button>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-foreground">4. Other details</h3>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Scope of Work">
          <Input value={form.scope} onChange={(e) => patch({ scope: e.target.value })} />
        </Field>
        <Field label="Location">
          <Input value={form.location} onChange={(e) => patch({ location: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4">
        <Field label="Other relevant details">
          <textarea
            className={`${nativeSelectClass} h-auto`}
            rows={3}
            value={form.other_details}
            onChange={(e) => patch({ other_details: e.target.value })}
            aria-label="Other relevant details"
          />
        </Field>
      </div>

      <div className="mt-6 flex flex-col gap-3 sm:flex-row">
        <Button
          onClick={() => handleSave(false)}
          disabled={award.isPending || editAward.isPending}
          className="flex-1"
        >
          {isEditing
            ? editAward.isPending
              ? "Saving changes…"
              : "Save changes"
            : award.isPending
              ? "Saving…"
              : "Save Awarded Entry"}
        </Button>
        {isEditing && (
          <Button onClick={() => onDone?.()} disabled={editAward.isPending} variant="outline" className="flex-1">
            {savedEdit ? "Back to list" : "Cancel"}
          </Button>
        )}
        {!isEditing && alreadyAwarded && isMd && (
          <Button onClick={() => handleSave(true)} disabled={award.isPending} variant="outline" className="flex-1">
            Replace existing entry
          </Button>
        )}
      </div>
      <FormStatus status={status} />
    </div>
  );
}
