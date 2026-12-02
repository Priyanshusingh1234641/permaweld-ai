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
import { AUDIT_TYPE_OPTIONS, AWARDED_UNIT_OPTIONS, EMPTY_AWARDED, type AwardedRecord } from "@/types/tender";
import type { OfferOption } from "@/lib/api/tender";

// Mani's 21 May email, Awarded module. Replaces the old AddAwardedTab,
// which could only pick from a truncated native <select> of tenders, had
// no Product fields at all, no state, no "View quotation" link, and no
// guard against awarding the same offer twice.
export function AddAwardedTab() {
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";
  const meta = useTenderMeta();
  const offers = useOfferOptions();
  const awarded = useAwardedTenders();
  const { award } = useTenderMutations();

  const [picked, setPicked] = React.useState<OfferOption | null>(null);
  const [form, setForm] = React.useState<AwardedRecord>(EMPTY_AWARDED);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const [dirty, setDirty] = React.useState(false);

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
    setForm((f) => ({
      ...f,
      offer_no: option.offer_no,
      // Auto-selected from the linked quotation, still changeable.
      category: option.category === "Service" ? "Service" : "Product",
      client_name: option.client_name,
      address: option.address,
      state: option.state || f.state,
      state_code: stateCodes[option.state] ?? f.state_code,
      awarded_value: option.value || f.awarded_value,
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

  async function handleSave(confirmReplace = false) {
    if (!form.offer_no) return setStatus({ type: "error", text: "Please pick an offer number first" });
    if (!form.client_name.trim()) return setStatus({ type: "error", text: "Client name is required" });
    if (!Number(form.awarded_value)) return setStatus({ type: "error", text: "Awarded value is required" });
    if (!form.po_date) return setStatus({ type: "error", text: "Award / P.O. date is required" });

    setStatus(null);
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
      <h3 className="font-display mb-2 text-sm font-semibold text-foreground">1. Pick the quotation or tender</h3>
      <OfferPicker
        options={offers.data?.options ?? []}
        loading={offers.isLoading}
        selected={form.offer_no}
        onPick={handlePick}
      />

      {picked && (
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

      {alreadyAwarded && (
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
        </Field>
        <Field label="Offer No. *">
          <Input value={form.offer_no} onChange={(e) => patch({ offer_no: e.target.value })} aria-label="Offer number" />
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
              <select className={nativeSelectClass} value={form.unit} onChange={(e) => patch({ unit: e.target.value })} aria-label="Unit">
                {AWARDED_UNIT_OPTIONS.map((u) => (
                  <option key={u}>{u}</option>
                ))}
              </select>
            </Field>
          </div>
        </>
      )}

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
        <Button onClick={() => handleSave(false)} disabled={award.isPending} className="flex-1">
          {award.isPending ? "Saving…" : "Save Awarded Entry"}
        </Button>
        {alreadyAwarded && isMd && (
          <Button onClick={() => handleSave(true)} disabled={award.isPending} variant="outline" className="flex-1">
            Replace existing entry
          </Button>
        )}
      </div>
      <FormStatus status={status} />
    </div>
  );
}
