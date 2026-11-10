"use client";
import * as React from "react";
import { FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { describeError } from "@/lib/utils/error";
import { formatInr, formatNumber } from "@/lib/utils/format";
import {
  useApproveTenderDraftMutation,
  useParseTenderPdfMutation,
  useRejectTenderDraftMutation,
  useTenderDrafts,
  useUpcomingTenderDeadlines,
} from "@/hooks/use-tender-parser";
import type { TenderDraft, TenderField } from "@/types/tender-parser";

// MASTER TASK v4, Phase 4 — Tender Parser (extends the Document Intake
// Agent). Every extracted field shows its own confidence; a human
// reviews and corrects before anything is saved into the existing
// tender tracking module. Deadline reminders are in-app only (the
// upcoming-deadlines list below + a daily scheduler sweep) — never
// email/WhatsApp.

function ConfidenceBadge({ confidence }: { confidence: TenderField["confidence"] }) {
  if (confidence === "high") return null;
  return <Badge variant={confidence === "medium" ? "warning" : "danger"}>{confidence} confidence</Badge>;
}

function UpcomingDeadlinesCard() {
  const deadlines = useUpcomingTenderDeadlines();
  if (!deadlines.data || deadlines.data.upcoming.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Upcoming Tender Deadlines</CardTitle>
        <CardDescription>In-app reminders only — the same daily sweep that notifies desk2/md.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1.5">
          {deadlines.data.upcoming.map((d, i) => (
            <li key={i} className="flex items-center justify-between text-sm">
              <span className="text-foreground">
                {d.tender_no ?? "Unnamed tender"} — {d.deadline_label}
              </span>
              <Badge variant={d.days_remaining === 0 ? "danger" : "warning"}>
                {d.days_remaining === 0 ? "today" : `in ${d.days_remaining} day(s)`}
              </Badge>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function TenderDraftCard({ draft }: { draft: TenderDraft }) {
  const approveMutation = useApproveTenderDraftMutation();
  const rejectMutation = useRejectTenderDraftMutation();
  const { extraction } = draft;

  const [offerNo, setOfferNo] = React.useState(extraction.tender_no.value ?? "");
  const [clientName, setClientName] = React.useState(extraction.buyer.value ?? "");
  const [tenderValue, setTenderValue] = React.useState(extraction.emd_amount.value != null ? String(extraction.emd_amount.value) : "");

  async function handleApprove() {
    await approveMutation.mutateAsync({
      draftId: draft.draft_id,
      entry: {
        offer_no: offerNo.trim(),
        client_name: clientName.trim(),
        tender_value: tenderValue ? Number(tenderValue) : undefined,
        validity: extraction.bid_end_date.value ?? undefined,
        remarks: extraction.eligibility_notes.value ?? undefined,
        product_type: extraction.boq_items[0]?.description,
        quantity: extraction.boq_items[0]?.qty != null ? String(extraction.boq_items[0].qty) : undefined,
        unit: extraction.boq_items[0]?.unit ?? undefined,
      },
    });
  }

  const canApprove = Boolean(offerNo.trim() && clientName.trim());

  return (
    <Card>
      <CardContent className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">{draft.source_filename}</p>
          {draft.status === "approved" && <Badge variant="success">Saved — {draft.saved_offer_no}</Badge>}
          {draft.status === "rejected" && <Badge variant="danger">Rejected</Badge>}
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <label className="text-xs font-medium text-muted-foreground">Tender / Offer No</label>
            {draft.status === "draft" ? (
              <Input value={offerNo} onChange={(e) => setOfferNo(e.target.value)} />
            ) : (
              <p className="mt-1.5 text-sm text-foreground">{extraction.tender_no.value ?? "data not available"}</p>
            )}
            <ConfidenceBadge confidence={extraction.tender_no.confidence} />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">Buyer / Client</label>
            {draft.status === "draft" ? (
              <Input value={clientName} onChange={(e) => setClientName(e.target.value)} />
            ) : (
              <p className="mt-1.5 text-sm text-foreground">{extraction.buyer.value ?? "data not available"}</p>
            )}
            <ConfidenceBadge confidence={extraction.buyer.confidence} />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">EMD Amount</label>
            {draft.status === "draft" ? (
              <Input type="number" value={tenderValue} onChange={(e) => setTenderValue(e.target.value)} />
            ) : (
              <p className="mt-1.5 text-sm text-foreground">{extraction.emd_amount.value != null ? formatInr(extraction.emd_amount.value) : "data not available"}</p>
            )}
            <ConfidenceBadge confidence={extraction.emd_amount.confidence} />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">Bid Submission Deadline</label>
            <p className="mt-1.5 text-sm text-foreground">{extraction.bid_end_date.value ?? "data not available"}</p>
            <ConfidenceBadge confidence={extraction.bid_end_date.confidence} />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">Pre-bid Meeting Date</label>
            <p className="mt-1.5 text-sm text-foreground">{extraction.pre_bid_date.value ?? "data not available"}</p>
            <ConfidenceBadge confidence={extraction.pre_bid_date.confidence} />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">Bid Opening Date</label>
            <p className="mt-1.5 text-sm text-foreground">{extraction.opening_date.value ?? "data not available"}</p>
            <ConfidenceBadge confidence={extraction.opening_date.confidence} />
          </div>
        </div>

        {extraction.eligibility_notes.value && (
          <div>
            <label className="text-xs font-medium text-muted-foreground">Eligibility Notes</label>
            <p className="mt-1 text-sm text-foreground">{extraction.eligibility_notes.value}</p>
            <ConfidenceBadge confidence={extraction.eligibility_notes.confidence} />
          </div>
        )}

        {extraction.boq_items.length > 0 && (
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-xs">
              <thead className="bg-surface-muted text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">BOQ Item</th>
                  <th className="px-3 py-2 text-left font-medium">Qty</th>
                  <th className="px-3 py-2 text-left font-medium">Confidence</th>
                </tr>
              </thead>
              <tbody>
                {extraction.boq_items.map((item, i) => (
                  <tr key={i} className="border-t border-border">
                    <td className="px-3 py-2 text-foreground">{item.description}</td>
                    <td className="px-3 py-2 tabular-nums text-foreground">
                      {item.qty != null ? formatNumber(item.qty) : "data not available"} {item.unit ?? ""}
                    </td>
                    <td className="px-3 py-2">
                      <ConfidenceBadge confidence={item.confidence} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {draft.status === "draft" && (
          <div className="flex items-center gap-2 border-t border-border pt-3">
            <Button size="sm" onClick={handleApprove} disabled={!canApprove || approveMutation.isPending}>
              {approveMutation.isPending ? "Saving..." : "Confirm & save to Tender module"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => rejectMutation.mutate(draft.draft_id)} disabled={rejectMutation.isPending}>
              Reject
            </Button>
          </div>
        )}
        {approveMutation.isError && <p className="text-xs text-danger">{describeError(approveMutation.error).description}</p>}
      </CardContent>
    </Card>
  );
}

export function TenderParserTab() {
  const [file, setFile] = React.useState<File | null>(null);
  const parseMutation = useParseTenderPdfMutation();
  const draftsQuery = useTenderDrafts("draft");

  async function handleParse() {
    if (!file) return;
    await parseMutation.mutateAsync(file);
    setFile(null);
  }

  return (
    <div className="space-y-4">
      <UpcomingDeadlinesCard />

      <Card>
        <CardContent className="space-y-2 p-5">
          <div className="flex items-center gap-2">
            <FileText className="size-4 text-muted-foreground" />
            <p className="text-sm font-semibold text-foreground">Upload a tender PDF (GeM or other)</p>
          </div>
          <div className="flex max-w-xl items-center gap-3">
            <input type="file" accept=".pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm text-foreground" />
            <Button size="sm" onClick={handleParse} disabled={!file || parseMutation.isPending}>
              {parseMutation.isPending ? "Parsing..." : "Parse"}
            </Button>
          </div>
          {parseMutation.isError && <p className="text-xs text-danger">{describeError(parseMutation.error).description}</p>}
        </CardContent>
      </Card>

      {draftsQuery.isLoading && <SectionSkeleton rows={2} />}
      {draftsQuery.isError && <ErrorState description="Could not load tender drafts." onRetry={() => draftsQuery.refetch()} />}
      {draftsQuery.data && draftsQuery.data.drafts.length === 0 && (
        <EmptyState icon={FileText} title="No pending tender drafts" description="Upload a tender PDF above to see it here." />
      )}
      {draftsQuery.data?.drafts.map((d) => <TenderDraftCard key={d.draft_id} draft={d} />)}
    </div>
  );
}
