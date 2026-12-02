"use client";
import * as React from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { downloadBlob } from "@/lib/utils/download";
import { useQuotationHistory, useQuotationMutations } from "@/hooks/use-quotation";
import type { EditQuote, QuotationHistoryEntry } from "@/types/quotation";
import type { Role } from "@/types/auth";

// Port of web/src/pages/Quotation.tsx's PastQuotationsTab — same
// "each desk sees only what it saved, md sees all" filter, same
// Edit/Download/Delete actions.
//
// Phase 72 — `initialSearch` (optional) seeds the search box on mount for
// the OPEN_QUOTATION ui_action ("Quotation Q-22 kholo" → lands here with
// that quote already filtered to the top). Read once; the user's own
// typing after that remains the only source of truth, same as
// customer-lookup/page.tsx's identical pattern for OPEN_CUSTOMER.
export function PastQuotationsTab({ onEdit, role, initialSearch }: { onEdit: (q: EditQuote) => void; role?: Role; initialSearch?: string }) {
  const { data, isLoading, isError, refetch } = useQuotationHistory();
  const { remove, download } = useQuotationMutations();
  const [search, setSearch] = React.useState(initialSearch ?? "");

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError) return <ErrorState description="Could not load past quotations." onRetry={() => refetch()} />;

  const quotes = data?.quotes ?? [];
  const filtered = quotes
    .filter((q) => (role === "md" || !role ? true : q.saved_by === role))
    .filter((q) => (search ? JSON.stringify(q).toLowerCase().includes(search.toLowerCase()) : true));

  async function handleDownload(quoteNo: string) {
    const { blob } = await download(quoteNo);
    downloadBlob(blob, `Quotation_${quoteNo.replace(/\//g, "_")}.pdf`);
  }

  async function handleDelete(quoteNo: string) {
    if (!window.confirm(`Delete quotation ${quoteNo}?`)) return;
    await remove.mutateAsync(quoteNo);
  }

  return (
    <div>
      <Input placeholder="Search quotes…" value={search} onChange={(e) => setSearch(e.target.value)} className="mb-3 max-w-sm" />
      <div className="space-y-2">
        {filtered.map((q: QuotationHistoryEntry) => {
          const isDraft = q.status === "draft";
          return (
            <div key={q.quote_no} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border p-3 text-sm">
              <div>
                <b>{q.quote_no}</b> — {q.client} — {formatInr(q.grand_total)}
                <span
                  className={`ml-2 rounded-[var(--radius-control)] px-1.5 py-0.5 text-xs font-medium ${
                    isDraft ? "bg-warning-soft text-warning" : "bg-success-soft text-success"
                  }`}
                >
                  {isDraft ? "Draft" : "Final"}
                </span>
                <span className="ml-2 text-xs text-muted-foreground">{q.date}</span>
                {q.last_edited_by && (
                  <div className="text-xs text-muted-foreground">
                    Last edited by {q.last_edited_by} on {q.updated_at ?? q.created_at ?? q.date}
                  </div>
                )}
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => onEdit(q)}>
                  Edit
                </Button>
                {!isDraft && (
                  <Button size="sm" variant="outline" onClick={() => handleDownload(q.quote_no)}>
                    Download
                  </Button>
                )}
                <Button size="sm" variant="destructive" onClick={() => handleDelete(q.quote_no)}>
                  Delete
                </Button>
              </div>
            </div>
          );
        })}
        {filtered.length === 0 && <p className="text-sm text-muted-foreground">No quotations found.</p>}
      </div>
    </div>
  );
}
