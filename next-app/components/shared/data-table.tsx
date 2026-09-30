"use client";
import * as React from "react";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/shared/state-views";
import { Inbox } from "lucide-react";

// Generic "dump columns from row keys" table — the pattern
// FULL_MIGRATION_AUDIT.md found repeated across Tender (Data tab),
// Forecasting (Demand), ImportPlanning (4 tabs), VisitTracker (All
// Visits), and more. One shared, tested implementation instead of N
// copy-pasted ones.
export interface DataTableProps {
  rows: Record<string, unknown>[];
  /** Explicit column order/subset. Defaults to every key of the first row. */
  columns?: string[];
  searchable?: boolean;
  maxRows?: number;
  emptyLabel?: string;
}

export function DataTable({ rows, columns, searchable = false, maxRows = 100, emptyLabel = "No data available." }: DataTableProps) {
  const [search, setSearch] = React.useState("");

  if (rows.length === 0) {
    return <EmptyState icon={Inbox} title="No data" description={emptyLabel} />;
  }

  const cols = columns ?? Object.keys(rows[0]);
  const filtered = searchable && search ? rows.filter((r) => JSON.stringify(r).toLowerCase().includes(search.toLowerCase())) : rows;
  const shown = filtered.slice(0, maxRows);

  return (
    <div>
      {searchable && (
        <Input
          placeholder="Search…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="mb-3 max-w-sm"
        />
      )}
      <div className="overflow-x-auto rounded-[var(--radius-card)] border border-border">
        <table className="w-full text-left text-xs">
          <thead className="bg-surface-muted">
            <tr>
              {cols.map((c) => (
                <th key={c} className="whitespace-nowrap px-3 py-2 font-medium text-muted-foreground">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((row, i) => (
              <tr key={i} className="border-t border-border">
                {cols.map((c) => (
                  <td key={c} className="tabular-nums whitespace-nowrap px-3 py-1.5 text-foreground">
                    {String(row[c] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {filtered.length > maxRows && (
        <p className="mt-2 text-xs text-muted-foreground">
          Showing {maxRows} of {filtered.length} rows
        </p>
      )}
    </div>
  );
}
