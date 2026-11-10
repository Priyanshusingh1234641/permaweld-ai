"use client";
import * as React from "react";
import { FileText, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import {
  useApproveRfqDraftMutation,
  useCreateRfqDraftMutation,
  useRejectRfqDraftMutation,
  useRfqDrafts,
} from "@/hooks/use-rfq";
import { useAuthStore } from "@/stores/auth-store";
import { describeError } from "@/lib/utils/error";
import { downloadBlob } from "@/lib/utils/download";
import { formatNumber } from "@/lib/utils/format";
import type { RfqDraftRecord } from "@/types/rfq";

// Smart RFQ Quote Agent — MASTER TASK v4, Phase 1. Extracts customer/
// items/qty/delivery place from pasted RFQ text, matches items to real
// Tally stock items, and prices ONLY from real sources (shown per
// line with source + date) — never a fabricated number. A line with
// no real price or no matched item is flagged "needs review"; MD must
// supply a price override for those before approving. Approving
// generates the real quotation PDF via the SAME, unchanged /generate
// pipeline every other quotation already uses.

function PriceCell({ item }: { item: RfqDraftRecord["draft"]["line_items"][number] }) {
  if (item.rate == null) {
    return <span className="text-xs font-medium text-danger">price needed</span>;
  }
  const sourceLabel =
    item.price_source === "last_price_to_this_customer"
      ? "last price to this customer"
      : item.price_source === "last_price_to_any_customer"
        ? "last price to any customer"
        : "price list";
  return (
    <div className="text-sm">
      <span className="tabular-nums text-foreground">Rs {formatNumber(item.rate)}</span>
      <p className="text-xs text-muted-foreground">
        {sourceLabel}
        {item.price_date ? ` (${item.price_date})` : ""}
      </p>
    </div>
  );
}

function DraftCard({ record }: { record: RfqDraftRecord }) {
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";
  const approveMutation = useApproveRfqDraftMutation();
  const rejectMutation = useRejectRfqDraftMutation();
  const [clientName, setClientName] = React.useState(record.draft.customer_name ?? "");
  const [overrides, setOverrides] = React.useState<Record<string, string>>({});

  const needsReviewLines = record.draft.line_items.filter((li) => li.needs_review);

  async function handleApprove() {
    if (!clientName.trim()) return;
    const parsedOverrides: Record<string, number> = {};
    for (const line of needsReviewLines) {
      const raw = overrides[line.description_raw];
      if (raw) parsedOverrides[line.description_raw] = Number(raw);
    }
    const { blob } = await approveMutation.mutateAsync({
      draftId: record.draft_id,
      payload: { client: { name: clientName.trim() }, overrides: parsedOverrides },
    });
    downloadBlob(blob, `RFQ_Quotation_${record.draft_id}.pdf`);
  }

  return (
    <Card>
      <CardContent className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <p className="text-sm font-semibold text-foreground">{record.draft.customer_name ?? "Customer not identified"}</p>
            {record.draft.delivery_place && <p className="text-xs text-muted-foreground">Deliver to {record.draft.delivery_place}</p>}
          </div>
          {record.status === "draft" && record.draft.any_line_needs_review && <Badge variant="warning">Needs review</Badge>}
          {record.status === "approved" && <Badge variant="success">Approved — {record.quote_no}</Badge>}
          {record.status === "rejected" && <Badge variant="danger">Rejected</Badge>}
        </div>

        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-xs">
            <thead className="bg-surface-muted text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Item</th>
                <th className="px-3 py-2 text-left font-medium">Matched Tally item</th>
                <th className="px-3 py-2 text-left font-medium">Qty</th>
                <th className="px-3 py-2 text-left font-medium">Price</th>
                <th className="px-3 py-2 text-left font-medium">GST</th>
                <th className="px-3 py-2 text-left font-medium">Stock</th>
              </tr>
            </thead>
            <tbody>
              {record.draft.line_items.map((item, i) => (
                <tr key={i} className="border-t border-border">
                  <td className="px-3 py-2 text-foreground">{item.description_raw}</td>
                  <td className="px-3 py-2">
                    {item.tally_item_name ? (
                      <span className="text-foreground">
                        {item.tally_item_name}
                        {item.item_match_confidence === "low" && (
                          <Badge variant="warning" className="ml-1.5">
                            low confidence
                          </Badge>
                        )}
                      </span>
                    ) : (
                      <span className="text-xs font-medium text-danger">no match found</span>
                    )}
                  </td>
                  <td className="px-3 py-2 tabular-nums text-foreground">
                    {formatNumber(item.qty)} {item.unit ?? ""}
                  </td>
                  <td className="px-3 py-2">
                    {record.status === "draft" && item.rate == null && isMd ? (
                      <Input
                        type="number"
                        placeholder="rate"
                        className="h-7 w-24 text-xs"
                        value={overrides[item.description_raw] ?? ""}
                        onChange={(e) => setOverrides((prev) => ({ ...prev, [item.description_raw]: e.target.value }))}
                      />
                    ) : (
                      <PriceCell item={item} />
                    )}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {item.gst_rate_percent != null ? `${item.gst_rate_percent}%` : "data not available"}
                  </td>
                  <td className="px-3 py-2 tabular-nums text-muted-foreground">
                    {item.stock_available_qty != null ? formatNumber(item.stock_available_qty) : "data not available"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {record.status === "draft" && isMd && (
          <div className="space-y-2 border-t border-border pt-3">
            <div className="flex items-center gap-2">
              <label className="text-xs font-medium text-muted-foreground">Client name (for the quotation)</label>
            </div>
            <Input value={clientName} onChange={(e) => setClientName(e.target.value)} placeholder="Client name" className="max-w-sm" />
            <div className="flex items-center gap-2">
              <Button size="sm" onClick={handleApprove} disabled={!clientName.trim() || approveMutation.isPending}>
                {approveMutation.isPending ? "Approving..." : "Approve & generate quotation"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => rejectMutation.mutate(record.draft_id)} disabled={rejectMutation.isPending}>
                Reject
              </Button>
            </div>
            {approveMutation.isError && <p className="text-xs text-danger">{describeError(approveMutation.error).description}</p>}
          </div>
        )}
        {record.status === "draft" && !isMd && (
          <p className="border-t border-border pt-3 text-xs text-muted-foreground">Waiting for MD to approve or reject.</p>
        )}
      </CardContent>
    </Card>
  );
}

export function RfqDraftTab() {
  const [rfqText, setRfqText] = React.useState("");
  const createMutation = useCreateRfqDraftMutation();
  const draftsQuery = useRfqDrafts("draft");

  async function handleCreate() {
    if (!rfqText.trim()) return;
    await createMutation.mutateAsync(rfqText.trim());
    setRfqText("");
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-2 p-5">
          <div className="flex items-center gap-2">
            <FileText className="size-4 text-muted-foreground" />
            <p className="text-sm font-semibold text-foreground">Paste an RFQ</p>
          </div>
          <textarea
            value={rfqText}
            onChange={(e) => setRfqText(e.target.value)}
            placeholder="Paste the RFQ text here (e.g. an email asking for a quotation)..."
            rows={5}
            className="flex w-full rounded-[var(--radius-control)] border border-border bg-surface px-3 py-2 text-sm text-foreground shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
          />
          <Button size="sm" onClick={handleCreate} disabled={!rfqText.trim() || createMutation.isPending}>
            {createMutation.isPending ? (
              <>
                <Loader2 className="mr-1.5 size-3.5 animate-spin" /> Extracting...
              </>
            ) : (
              "Create draft"
            )}
          </Button>
          {createMutation.isError && <p className="text-xs text-danger">{describeError(createMutation.error).description}</p>}
        </CardContent>
      </Card>

      {draftsQuery.isLoading && <CardSkeleton />}
      {draftsQuery.isError && <ErrorState description="Could not load RFQ drafts." onRetry={() => draftsQuery.refetch()} />}
      {draftsQuery.data && draftsQuery.data.drafts.length === 0 && (
        <p className="text-sm text-muted-foreground">No pending RFQ drafts.</p>
      )}
      {draftsQuery.data?.drafts.map((record) => <DraftCard key={record.draft_id} record={record} />)}
    </div>
  );
}
