"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { RecordList } from "@/components/shared/record-list";
import { LinkedRecordsPanel } from "@/components/shared/linked-records-panel";
import { formatInr } from "@/lib/utils/format";
import { downloadBlob } from "@/lib/utils/download";
import { useQuotationHistory, useQuotationMutations } from "@/hooks/use-quotation";
import type { ListColumn } from "@/lib/domain/record-list";
import type { EditQuote, QuotationHistoryEntry } from "@/types/quotation";
import type { Role } from "@/types/auth";

// PART 5 — the Quotations list on the shared RecordList: search, filters
// (category, date range, state, client, status), sort, pagination and
// Excel export, plus the Quotation <-> Awarded <-> Sales chain panel for
// whichever row is selected.
//
// Phase 72's `initialSearch` still works: a "?quote=<quote_no>" param
// (lib/actions/action-registry.ts) lands here with that reference already
// in the search box, and now also opens its chain panel.
export function PastQuotationsTab({
  onEdit,
  role,
  initialSearch,
}: {
  onEdit: (q: EditQuote) => void;
  role?: Role;
  initialSearch?: string;
}) {
  const { data, isLoading, isError, refetch } = useQuotationHistory();
  const { remove, download } = useQuotationMutations();
  const [selected, setSelected] = React.useState<string>(initialSearch ?? "");

  // Backend already filters by the real session role; this mirrors it so
  // the count shown matches what the user can actually act on.
  const quotes = (data?.quotes ?? []).filter((q) => (role === "md" || !role ? true : q.saved_by === role));

  async function handleDownload(quoteNo: string) {
    const { blob } = await download(quoteNo);
    downloadBlob(blob, `Quotation_${quoteNo.replace(/\//g, "_")}.pdf`);
  }

  async function handleDelete(quoteNo: string) {
    if (!window.confirm(`Delete quotation ${quoteNo}? This cannot be undone.`)) return;
    await remove.mutateAsync(quoteNo);
    if (selected === quoteNo) setSelected("");
  }

  const columns: ListColumn<QuotationHistoryEntry>[] = React.useMemo(
    () => [
      { key: "quote_no", label: "Quotation No", value: (q) => q.quote_no },
      { key: "date", label: "Date", value: (q) => q.date ?? "", isDate: true },
      { key: "client", label: "Client", value: (q) => String(q.client ?? ""), filter: "client" },
      { key: "category", label: "Category", value: (q) => String(q.category ?? "Product"), filter: "category" },
      { key: "state", label: "State", value: (q) => String(q.state ?? q.client_state ?? "-"), filter: "state" },
      { key: "grand_total", label: "Total", value: (q) => Number(q.grand_total) || 0, numeric: true },
      { key: "status", label: "Status", value: (q) => String(q.status ?? "Draft"), filter: "status" },
      { key: "created_by", label: "Created By", value: (q) => String(q.saved_by ?? q.created_by ?? "-") },
    ],
    []
  );

  const selectedQuote = quotes.find((q) => q.quote_no === selected);

  return (
    <div>
      <RecordList
        rows={quotes}
        columns={columns}
        isLoading={isLoading}
        isError={isError}
        onRetry={() => refetch()}
        exportName="quotations"
        emptyMessage="No quotations yet. Create one from the New Quotation tab."
        rowKey={(q) => q.quote_no}
        onRowClick={(q) => setSelected(q.quote_no === selected ? "" : q.quote_no)}
        defaultSortKey="date"
        initialSearch={initialSearch}
      />

      {selectedQuote && (
        <div className="mt-4 rounded-[var(--radius-control)] border border-border p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-foreground">
              {selectedQuote.quote_no} — {String(selectedQuote.client ?? "")} —{" "}
              {formatInr(Number(selectedQuote.grand_total) || 0)}
            </span>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => onEdit(selectedQuote as EditQuote)}>
                Edit
              </Button>
              {/* quote_log.json stores lowercase draft/final; the Status
                  column normalises for display, so compare case-insensitively
                  rather than against one spelling. A draft has no PDF. */}
              {String(selectedQuote.status ?? "").toLowerCase() !== "draft" && (
                <Button size="sm" variant="outline" onClick={() => handleDownload(selectedQuote.quote_no)}>
                  Download PDF
                </Button>
              )}
              <Button size="sm" variant="destructive" onClick={() => handleDelete(selectedQuote.quote_no)}>
                Delete
              </Button>
            </div>
          </div>
          {selectedQuote.last_edited_by && (
            <p className="mb-3 text-xs text-muted-foreground">
              Last edited by {String(selectedQuote.last_edited_by)} on{" "}
              {String(selectedQuote.updated_at ?? selectedQuote.created_at ?? selectedQuote.date)}
            </p>
          )}
          <LinkedRecordsPanel offerNo={selectedQuote.quote_no} />
        </div>
      )}

      {!selectedQuote && quotes.length > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          Click a row to edit it, download its PDF, or see its linked Awarded entry and invoices.
        </p>
      )}
    </div>
  );
}
