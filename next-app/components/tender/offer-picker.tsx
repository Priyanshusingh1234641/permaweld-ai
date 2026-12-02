"use client";
import * as React from "react";
import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { formatInr } from "@/lib/utils/format";
import type { OfferOption } from "@/lib/api/tender";

// Mani's 21 May email: "Offer No.: searchable dropdown of existing
// quotations/tenders (show number, client, date, value)".
//
// A native <select> was what the old Awarded tab used, and it could only
// show "number — client" on one truncated line with no search at all.
// This is a search box over a real list instead, so all four fields stay
// readable and it works the same on a 360px phone as on a desktop.
export function OfferPicker({
  options,
  loading,
  selected,
  onPick,
}: {
  options: OfferOption[];
  loading?: boolean;
  selected: string;
  onPick: (option: OfferOption) => void;
}) {
  const [search, setSearch] = React.useState("");

  const filtered = React.useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return options.slice(0, 50);
    return options
      .filter((o) =>
        [o.offer_no, o.client_name, o.date, o.category, String(o.value)]
          .join(" ")
          .toLowerCase()
          .includes(needle)
      )
      .slice(0, 50);
  }, [options, search]);

  return (
    <div>
      <div className="relative">
        <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
        <Input
          className="pl-8"
          placeholder="Search by offer number, client or date…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Search quotations and tenders"
        />
      </div>

      {loading ? (
        <p className="mt-2 text-xs text-muted-foreground">Loading quotations…</p>
      ) : (
        <div className="mt-2 max-h-64 overflow-y-auto rounded-[var(--radius-control)] border border-border">
          {filtered.length === 0 ? (
            <p className="p-3 text-xs text-muted-foreground">
              {options.length === 0 ? "No quotations or tenders found yet." : "No match — try a different search."}
            </p>
          ) : (
            filtered.map((option) => {
              const isSelected = option.offer_no === selected;
              return (
                <button
                  key={`${option.source}:${option.offer_no}`}
                  type="button"
                  onClick={() => onPick(option)}
                  aria-pressed={isSelected}
                  className={`flex w-full flex-col gap-0.5 border-b border-border px-3 py-2 text-left last:border-b-0 hover:bg-surface-muted ${
                    isSelected ? "bg-accent-soft" : ""
                  }`}
                >
                  <span className="flex flex-wrap items-center gap-2 text-sm font-medium text-foreground">
                    {option.offer_no}
                    <span className="rounded-[var(--radius-control)] bg-surface-muted px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                      {option.source}
                    </span>
                    {option.already_awarded && (
                      <span className="rounded-[var(--radius-control)] bg-warning-soft px-1.5 py-0.5 text-[10px] font-medium text-warning">
                        Already awarded
                      </span>
                    )}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {option.client_name || "No client name"} · {option.date || "No date"} · {formatInr(option.value)} ·{" "}
                    {option.category}
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}
      {options.length > 50 && !search.trim() && (
        <p className="mt-1 text-xs text-muted-foreground">
          Showing the 50 most recent. Use the search box to find an older one.
        </p>
      )}
    </div>
  );
}
