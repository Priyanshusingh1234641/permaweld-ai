"use client";
import * as React from "react";
import { ScanLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { describeError } from "@/lib/utils/error";
import { formatNumber } from "@/lib/utils/format";
import {
  useApproveChallanDraftMutation,
  useChallanDrafts,
  useExtractChallanMutation,
  useRejectChallanDraftMutation,
} from "@/hooks/use-challan";
import type { ChallanDraft, ChallanField } from "@/types/challan";

// MASTER TASK v4, Phase 3 — Challan Vision OCR (extends the Document
// Intake Agent). Every extracted field shows its own confidence — a
// human reviews and can correct anything before anything is saved.
// Nothing is written to the real Stock Register until "Save" below is
// tapped; it then goes through the SAME /data-entry/stock-dispatch
// endpoint any other manual dispatch entry already uses.

function ConfidenceBadge({ confidence }: { confidence: ChallanField["confidence"] }) {
  if (confidence === "high") return null;
  return <Badge variant={confidence === "medium" ? "warning" : "danger"}>{confidence} confidence</Badge>;
}

function MatchSection({ draft }: { draft: ChallanDraft }) {
  const { dispatch_match, tally_match } = draft.match_report;
  return (
    <div className="space-y-1.5 rounded-[var(--radius-control)] border border-border bg-surface-muted p-3 text-xs">
      <p className="font-medium text-foreground">
        Dispatch report: {dispatch_match.found ? "a matching row was found" : "no matching row found"}
      </p>
      {dispatch_match.mismatches.map((m, i) => (
        <p key={i} className="text-danger">
          ⚠ {m}
        </p>
      ))}
      <p className="font-medium text-foreground">
        Tally invoice: {tally_match.found ? "a matching voucher was found" : "no matching voucher found"}
      </p>
      {tally_match.mismatches.map((m, i) => (
        <p key={i} className="text-danger">
          ⚠ {m}
        </p>
      ))}
    </div>
  );
}

function ChallanDraftCard({ draft }: { draft: ChallanDraft }) {
  const approveMutation = useApproveChallanDraftMutation();
  const rejectMutation = useRejectChallanDraftMutation();
  const { extraction } = draft;

  const [clientName, setClientName] = React.useState(extraction.customer_name.value ?? "");
  const [date, setDate] = React.useState(extraction.challan_date.value ?? "");
  const [invoiceNo, setInvoiceNo] = React.useState(extraction.challan_no.value ?? "");
  const [courier, setCourier] = React.useState(extraction.transporter.value ?? "");
  const [docketNo, setDocketNo] = React.useState(extraction.lr_no.value ?? "");
  const [items, setItems] = React.useState(
    extraction.items.map((it) => ({ included: true, description: it.description, qty: it.qty != null ? String(it.qty) : "", confidence: it.confidence }))
  );

  function updateItem(i: number, patch: Partial<(typeof items)[number]>) {
    setItems((prev) => prev.map((it, idx) => (idx === i ? { ...it, ...patch } : it)));
  }

  async function handleSave() {
    const entries = items
      .filter((it) => it.included && it.description.trim() && Number(it.qty) > 0)
      .map((it) => ({
        date,
        product: it.description.trim(),
        client_name: clientName.trim(),
        qty_dispatched: Number(it.qty),
        invoice_no: invoiceNo.trim(),
        courier: courier.trim(),
        docket_no: docketNo.trim(),
      }));
    if (entries.length === 0) return;
    await approveMutation.mutateAsync({ draftId: draft.draft_id, entries });
  }

  const canSave = Boolean(clientName.trim() && date) && items.some((it) => it.included && it.description.trim() && Number(it.qty) > 0);

  return (
    <Card>
      <CardContent className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">{draft.source_filename}</p>
          {draft.status === "approved" && <Badge variant="success">Saved to Stock Register</Badge>}
          {draft.status === "rejected" && <Badge variant="danger">Rejected</Badge>}
        </div>

        <MatchSection draft={draft} />

        {draft.status === "draft" ? (
          <>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div>
                <label className="text-xs font-medium text-muted-foreground">Customer</label>
                <Input value={clientName} onChange={(e) => setClientName(e.target.value)} />
                <ConfidenceBadge confidence={extraction.customer_name.confidence} />
              </div>
              <div>
                <label className="text-xs font-medium text-muted-foreground">Date</label>
                <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
                <ConfidenceBadge confidence={extraction.challan_date.confidence} />
              </div>
              <div>
                <label className="text-xs font-medium text-muted-foreground">Challan / Invoice No</label>
                <Input value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} />
                <ConfidenceBadge confidence={extraction.challan_no.confidence} />
              </div>
              <div>
                <label className="text-xs font-medium text-muted-foreground">Transporter</label>
                <Input value={courier} onChange={(e) => setCourier(e.target.value)} />
                <ConfidenceBadge confidence={extraction.transporter.confidence} />
              </div>
              <div>
                <label className="text-xs font-medium text-muted-foreground">LR / Docket No</label>
                <Input value={docketNo} onChange={(e) => setDocketNo(e.target.value)} />
                <ConfidenceBadge confidence={extraction.lr_no.confidence} />
              </div>
              <div>
                <label className="text-xs font-medium text-muted-foreground">Vehicle No</label>
                <p className="mt-1.5 text-sm text-foreground">{extraction.vehicle_no.value ?? "data not available"}</p>
                <ConfidenceBadge confidence={extraction.vehicle_no.confidence} />
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full text-xs">
                <thead className="bg-surface-muted text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2 text-left font-medium">Include</th>
                    <th className="px-3 py-2 text-left font-medium">Item</th>
                    <th className="px-3 py-2 text-left font-medium">Qty</th>
                    <th className="px-3 py-2 text-left font-medium">Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, i) => (
                    <tr key={i} className="border-t border-border">
                      <td className="px-3 py-2">
                        <input type="checkbox" checked={item.included} onChange={(e) => updateItem(i, { included: e.target.checked })} />
                      </td>
                      <td className="px-3 py-2">
                        <Input value={item.description} onChange={(e) => updateItem(i, { description: e.target.value })} className="h-7 text-xs" />
                      </td>
                      <td className="px-3 py-2">
                        <Input
                          type="number"
                          value={item.qty}
                          onChange={(e) => updateItem(i, { qty: e.target.value })}
                          className="h-7 w-20 text-xs"
                        />
                      </td>
                      <td className="px-3 py-2">
                        <ConfidenceBadge confidence={item.confidence} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex items-center gap-2">
              <Button size="sm" onClick={handleSave} disabled={!canSave || approveMutation.isPending}>
                {approveMutation.isPending ? "Saving..." : "Save to Stock Register"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => rejectMutation.mutate(draft.draft_id)} disabled={rejectMutation.isPending}>
                Reject
              </Button>
            </div>
            {approveMutation.isError && <p className="text-xs text-danger">{describeError(approveMutation.error).description}</p>}
          </>
        ) : (
          draft.saved_entries && (
            <p className="text-xs text-muted-foreground">
              Saved {draft.saved_entries.length} entr{draft.saved_entries.length === 1 ? "y" : "ies"}:{" "}
              {draft.saved_entries.map((e) => `${e.product} (${formatNumber(e.qty_dispatched)})`).join(", ")}
            </p>
          )
        )}
      </CardContent>
    </Card>
  );
}

export function ChallanOcrTab() {
  const [file, setFile] = React.useState<File | null>(null);
  const extractMutation = useExtractChallanMutation();
  const draftsQuery = useChallanDrafts("draft");

  async function handleExtract() {
    if (!file) return;
    await extractMutation.mutateAsync(file);
    setFile(null);
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-2 p-5">
          <div className="flex items-center gap-2">
            <ScanLine className="size-4 text-muted-foreground" />
            <p className="text-sm font-semibold text-foreground">Scan a delivery challan or gate pass</p>
          </div>
          <div className="flex max-w-xl items-center gap-3">
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.webp"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="text-sm text-foreground"
            />
            <Button size="sm" onClick={handleExtract} disabled={!file || extractMutation.isPending}>
              {extractMutation.isPending ? "Extracting..." : "Extract"}
            </Button>
          </div>
          {extractMutation.isError && <p className="text-xs text-danger">{describeError(extractMutation.error).description}</p>}
        </CardContent>
      </Card>

      {draftsQuery.isLoading && <SectionSkeleton rows={2} />}
      {draftsQuery.isError && <ErrorState description="Could not load challan drafts." onRetry={() => draftsQuery.refetch()} />}
      {draftsQuery.data && draftsQuery.data.drafts.length === 0 && (
        <EmptyState icon={ScanLine} title="No pending challan scans" description="Scan a challan above to see it here." />
      )}
      {draftsQuery.data?.drafts.map((d) => <ChallanDraftCard key={d.draft_id} draft={d} />)}
    </div>
  );
}
