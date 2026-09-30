"use client";
import * as React from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DataTable } from "@/components/shared/data-table";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { EMPTY_AWARDED, type AwardedRecord } from "@/types/tender";
import { useAwardedTenders, useSavedTenders, useTenderMutations } from "@/hooks/use-tender";
import { describeError } from "@/lib/utils/error";

// Port of web/src/pages/Tender.tsx's AwardedListTab.
function AwardedListTab() {
  const { data, isLoading, isError, refetch } = useAwardedTenders();

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError) return <ErrorState description="Could not load awarded orders." onRetry={() => refetch()} />;

  const rows = data?.rows ?? [];
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No awarded orders yet. Add from &quot;Add Awarded&quot; tab.</p>;
  }

  const totalValue = rows.reduce((s, r) => s + (Number(r.awarded_value) || 0), 0);
  const productCount = rows.filter((r) => r.category === "Product").length;

  const displayRows = rows.map((a) => ({
    "Offer No": a.offer_no,
    Client: a.client_name,
    "PO No": a.po_no,
    Value: formatInr(Number(a.awarded_value) || 0),
    "PO Date": a.po_date,
    Frequency: a.frequency,
  }));

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <MetricCard label="Total Awarded" value={rows.length} tone="success" />
        <MetricCard label="Total Value" value={formatInr(totalValue)} />
        <MetricCard label="Products" value={productCount} tone="warning" />
      </div>
      <DataTable rows={displayRows} />
    </div>
  );
}

// Port of web/src/pages/Tender.tsx's AddAwardedTab — pre-fills from a
// selected saved tender offer, same POST /api/tender/awarded payload.
function AddAwardedTab() {
  const saved = useSavedTenders();
  const { award } = useTenderMutations();
  const [selected, setSelected] = React.useState("");
  const [form, setForm] = React.useState<AwardedRecord>(EMPTY_AWARDED);
  const [status, setStatus] = React.useState<SaveStatus>(null);

  // A user-driven select change, not async data arriving — so the pre-fill
  // happens directly in the handler instead of an effect keyed on
  // `selected` (avoids react-hooks/set-state-in-effect and matches exactly
  // how the legacy page only re-derives the form when the dropdown itself
  // changes).
  function handleSelect(offerNo: string) {
    setSelected(offerNo);
    const t = (saved.data?.rows ?? []).find((x) => x.offer_no === offerNo);
    if (t) {
      setForm((f) => ({
        ...f,
        offer_no: t.offer_no,
        category: t.category,
        client_name: t.client_name,
        address: t.address,
        awarded_value: t.tender_value,
        service_type: t.service_type ?? "",
        type_of_audit: t.audit_type ?? "",
        no_of_audits: t.no_audits ?? "",
        po_validity: t.validity ?? "12",
      }));
    }
  }

  async function handleSave() {
    if (!selected) {
      setStatus({ type: "error", text: "Select a tender offer no first" });
      return;
    }
    setStatus(null);
    try {
      await award.mutateAsync(form);
      setStatus({ type: "success", text: "Awarded order saved!" });
      setSelected("");
      setForm(EMPTY_AWARDED);
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div className="max-w-3xl">
      <Field label="Select Offer No">
        <select className={nativeSelectClass} value={selected} onChange={(e) => handleSelect(e.target.value)}>
          <option value="">-- Select --</option>
          {(saved.data?.rows ?? []).map((t) => (
            <option key={t.offer_no} value={t.offer_no}>
              {t.offer_no} — {t.client_name}
            </option>
          ))}
        </select>
      </Field>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Category">
          <select className={nativeSelectClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Offer No">
          <Input value={form.offer_no} onChange={(e) => setForm({ ...form, offer_no: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Client Name">
          <Input value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
        </Field>
        <Field label="Address">
          <Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="Awarded Value (Rs)">
          <Input type="number" step={1000} value={form.awarded_value} onChange={(e) => setForm({ ...form, awarded_value: Number(e.target.value) })} />
        </Field>
        <Field label="PO Number">
          <Input value={form.po_no} onChange={(e) => setForm({ ...form, po_no: e.target.value })} />
        </Field>
        <Field label="PO Date">
          <Input type="date" value={form.po_date} onChange={(e) => setForm({ ...form, po_date: e.target.value })} />
        </Field>
      </div>

      <h4 className="mb-2 mt-4 text-sm font-semibold text-foreground">Service / Audit Details</h4>
      <div className="grid grid-cols-3 gap-4">
        <Field label="Type of Service/Audit">
          <Input value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
        </Field>
        <Field label="Type of Audit">
          <Input value={form.type_of_audit} onChange={(e) => setForm({ ...form, type_of_audit: e.target.value })} />
        </Field>
        <Field label="No. of Audits">
          <Input value={form.no_of_audits} onChange={(e) => setForm({ ...form, no_of_audits: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="PO Validity (months)">
          <Input value={form.po_validity} onChange={(e) => setForm({ ...form, po_validity: e.target.value })} />
        </Field>
        <Field label="Frequency">
          <Input value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })} />
        </Field>
        <Field label="Scope of Work">
          <Input value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4">
        <Field label="Location">
          <Input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4">
        <Field label="Remarks">
          <Input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
      </div>

      <Button onClick={handleSave} disabled={award.isPending} className="mt-6 w-full max-w-md">
        {award.isPending ? "Saving…" : "Save Awarded Order"}
      </Button>
      <FormStatus status={status} />
    </div>
  );
}

export function AwardedTab() {
  return (
    <Tabs defaultValue="list">
      <TabsList>
        <TabsTrigger value="list">Awarded List</TabsTrigger>
        <TabsTrigger value="add">Add Awarded</TabsTrigger>
      </TabsList>
      <TabsContent value="list">
        <AwardedListTab />
      </TabsContent>
      <TabsContent value="add">
        <AddAwardedTab />
      </TabsContent>
    </Tabs>
  );
}
