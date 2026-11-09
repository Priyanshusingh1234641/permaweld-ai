"use client";
import * as React from "react";
import { Mic, Square } from "lucide-react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { GstBreakdown } from "@/components/shared/gst-breakdown";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useDuplicateCheck } from "@/hooks/use-duplicate-check";
import { useSalesEntryMutation } from "@/hooks/use-data-entry";
import { useVoiceRecognition } from "@/hooks/use-voice-recognition";
import { voiceParseSales } from "@/lib/api/data-entry";
import type { DataEntryMeta, SalesEntryFormState } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";

const today = () => new Date().toISOString().slice(0, 10);

function emptyForm(): SalesEntryFormState {
  return {
    date: today(),
    client_name: "",
    entry_type: "Product",
    product: "",
    voucher_no: "",
    salesperson: "",
    narration: "",
    quantity: 1,
    rate: 0,
    state: "Karnataka",
    gst_pct: 18,
  };
}

// Direct port of web/src/pages/DataEntry.tsx's SalesEntryForm — same
// fields, same POST /api/data-entry/sales payload, same live duplicate
// check on voucher_no/client_name/date.
export function SalesEntryForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<SalesEntryFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const mutation = useSalesEntryMutation();

  // MASTER TASK v3, Part 7 — "voice entry with tap-to-save." Voice only
  // ever PRE-FILLS these same `form` fields the desk can already edit by
  // hand — the existing "Save Sales Entry" button below (unchanged) is
  // the only path that ever writes anything. Satisfies "voice never
  // writes" structurally: handleVoiceResult below calls setForm only.
  const [voiceNotice, setVoiceNotice] = React.useState<{ type: "success" | "error"; text: string } | null>(null);
  const [isParsingVoice, setIsParsingVoice] = React.useState(false);
  const voice = useVoiceRecognition(
    React.useCallback((transcript: string) => {
      setIsParsingVoice(true);
      setVoiceNotice(null);
      voiceParseSales(transcript)
        .then((result) => {
          if (result.status !== "OK") {
            setVoiceNotice({ type: "error", text: result.reason });
            return;
          }
          const d = result.draft;
          setForm((f) => ({
            ...f,
            client_name: d.client_name || f.client_name,
            product: d.product || f.product,
            quantity: d.quantity || f.quantity,
            rate: d.rate || f.rate,
            voucher_no: d.voucher_no || f.voucher_no,
            state: d.state || f.state,
            narration: d.narration || f.narration,
          }));
          setVoiceNotice({ type: "success", text: `Filled from: "${result.transcript}" — review before saving.` });
        })
        .catch((err) => setVoiceNotice({ type: "error", text: describeError(err).description }))
        .finally(() => setIsParsingVoice(false));
    }, [])
  );

  const dup = useDuplicateCheck(
    "sales",
    { voucher_no: form.voucher_no, client_name: form.client_name, entry_date: form.date },
    Boolean(form.voucher_no || form.client_name)
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      const res = await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Saved! Grand Total: ₹${res.grand_total.toLocaleString("en-IN")}` });
      setForm((f) => ({ ...f, client_name: "", product: "", voucher_no: "", narration: "", quantity: 1, rate: 0 }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  const value = form.quantity * form.rate;

  return (
    <form onSubmit={handleSubmit} className="max-w-2xl">
      {voice.isSupported && (
        <div className="mb-3 flex items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={voice.status === "listening" ? "destructive" : "outline"}
            onClick={() => (voice.status === "listening" ? voice.stop() : voice.start())}
            disabled={isParsingVoice}
          >
            {voice.status === "listening" ? (
              <>
                <Square className="mr-1 size-3.5" /> Stop
              </>
            ) : (
              <>
                <Mic className="mr-1 size-3.5" /> Fill by Voice
              </>
            )}
          </Button>
          {isParsingVoice && <span className="text-xs text-muted-foreground">Understanding what was said…</span>}
        </div>
      )}
      {voiceNotice && (
        <p className={`mb-3 rounded-[var(--radius-control)] px-3 py-2 text-xs ${voiceNotice.type === "success" ? "bg-accent-soft text-accent-foreground" : "bg-danger-soft text-danger"}`}>
          {voiceNotice.type === "success" ? "🎤 " : "⚠️ "}
          {voiceNotice.text}
        </p>
      )}
      {dup && dup.messages.length > 0 && (
        <div className="mb-3 space-y-1">
          {dup.messages.map((m, i) => (
            <p key={i} className="rounded-[var(--radius-control)] bg-warning-soft px-3 py-2 text-xs text-warning">
              ⚠️ Possible duplicate: {m}
            </p>
          ))}
        </div>
      )}
      {dup && !dup.found && dup.messages.length === 0 && (form.voucher_no || form.client_name) && (
        <p className="mb-3 rounded-[var(--radius-control)] bg-success-soft px-3 py-2 text-xs text-success">
          ✅ No duplicate found — safe to enter!
        </p>
      )}
      <div className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="se-clients" clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="Type">
          <select className={nativeSelectClass} value={form.entry_type} onChange={(e) => setForm({ ...form, entry_type: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Product/Consignee">
          <Input value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
        </Field>
        <Field label="Voucher No">
          <Input value={form.voucher_no} onChange={(e) => setForm({ ...form, voucher_no: e.target.value })} />
        </Field>
        <Field label="Salesperson">
          <select className={nativeSelectClass} value={form.salesperson} onChange={(e) => setForm({ ...form, salesperson: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.salesperson_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <Field label="Narration/Location">
          <Input value={form.narration} onChange={(e) => setForm({ ...form, narration: e.target.value })} />
        </Field>
        <Field label="Quantity">
          <Input type="number" step={0.5} value={form.quantity} onChange={(e) => setForm({ ...form, quantity: Number(e.target.value) })} />
        </Field>
        <Field label="Rate (Rs)">
          <Input type="number" step={100} value={form.rate} onChange={(e) => setForm({ ...form, rate: Number(e.target.value) })} />
        </Field>
        <Field label="State">
          <select className={nativeSelectClass} value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })}>
            {meta.states.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="GST %">
          <Input type="number" step={0.5} min={0} max={28} value={form.gst_pct} onChange={(e) => setForm({ ...form, gst_pct: Number(e.target.value) })} />
        </Field>
      </div>

      <h4 className="mb-2 mt-4 text-xs font-semibold tracking-wide text-muted-foreground">GST Calculation</h4>
      <GstBreakdown value={value} state={form.state} gstPct={form.gst_pct} />

      <Button type="submit" disabled={mutation.isPending} className="w-full">
        {mutation.isPending ? "Saving…" : "Save Sales Entry"}
      </Button>
      <FormStatus status={status} />
    </form>
  );
}
