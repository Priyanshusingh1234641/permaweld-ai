"use client";
import * as React from "react";
import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { formatInr } from "@/lib/utils/format";
import type { InvoiceAwarded } from "@/types/invoices";

// Mani's 21 May email, Sales module: "Pick an Awarded entry (searchable)".
//
// The old screen had a native <select> labelled "Link to PO" that showed
// one truncated line and only listed awards that already had a P.O.
// number — so an award without a P.O. yet could never be invoiced.
//
// Each row also shows what has ALREADY been invoiced against that award,
// so Lijo can see at a glance whether he is about to double-bill it.
export function AwardedPicker({
  rows,
  loading,
  selected,
  onPick,
}: {
  rows: InvoiceAwarded[];
  loading?: boolean;
  selected: string;
  onPick: (row: InvoiceAwarded) => void;
}) {
  const [search, setSearch] = React.useState("");

  const filtered = React.useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return rows.slice(0, 50);
    return rows
      .filter((r) =>
        [r.offer_no, r.client_name, r.po_no, r.po_date, r.type_of_supply, r.category]
          .filter(Boolean)
          .join(" ")
          .toLowerCase()
          .includes(needle)
      )
      .slice(0, 50);
  }, [rows, search]);

  return (
    <div>
      <div className="relative">
        <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
        <Input
          className="pl-8"
          placeholder="Search by offer number, client or P.O…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Search awarded entries"
        />
      </div>

      {loading ? (
        <p className="mt-2 text-xs text-muted-foreground">Loading awarded entries…</p>
      ) : (
        <div className="mt-2 max-h-64 overflow-y-auto rounded-[var(--radius-control)] border border-border">
          {filtered.length === 0 ? (
            <p className="p-3 text-xs text-muted-foreground">
              {rows.length === 0
                ? "No awarded entries yet. The Tender desk adds these from Tender → Awarded."
                : "No match — try a different search."}
            </p>
          ) : (
            filtered.map((row) => {
              const isSelected = row.offer_no === selected;
              const alreadyInvoiced = (row.invoiced_count ?? 0) > 0;
              return (
                <button
                  key={row.offer_no}
                  type="button"
                  onClick={() => onPick(row)}
                  aria-pressed={isSelected}
                  className={`flex w-full flex-col gap-0.5 border-b border-border px-3 py-2 text-left last:border-b-0 hover:bg-surface-muted ${
                    isSelected ? "bg-accent-soft" : ""
                  }`}
                >
                  <span className="flex flex-wrap items-center gap-2 text-sm font-medium text-foreground">
                    {row.offer_no}
                    {row.category && (
                      <span className="rounded-[var(--radius-control)] bg-surface-muted px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                        {row.category}
                      </span>
                    )}
                    {alreadyInvoiced && (
                      <span className="rounded-[var(--radius-control)] bg-warning-soft px-1.5 py-0.5 text-[10px] font-medium text-warning">
                        {row.invoiced_count} invoice{row.invoiced_count === 1 ? "" : "s"} already
                      </span>
                    )}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {row.client_name || "No client name"} · P.O. {row.po_no || "not recorded"} ·{" "}
                    {formatInr(row.awarded_value ?? 0)} awarded
                    {alreadyInvoiced ? ` · ${formatInr(row.invoiced_total ?? 0)} invoiced` : ""}
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}
      {rows.length > 50 && !search.trim() && (
        <p className="mt-1 text-xs text-muted-foreground">
          Showing the 50 most recent. Use the search box to find an older one.
        </p>
      )}
    </div>
  );
}
