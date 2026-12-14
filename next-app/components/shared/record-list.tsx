"use client";
import * as React from "react";
import { ArrowDown, ArrowUp, Download, Search, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { nativeSelectClass } from "@/components/shared/form-field";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { exportRowsToExcel } from "@/lib/utils/excel-export";
import {
  EMPTY_FILTERS,
  filterOptions,
  hasActiveFilter,
  paginate,
  visibleRows,
  type ListColumn,
  type ListFilters,
  type SortDirection,
} from "@/lib/domain/record-list";

// PART 5 — the one list surface behind Quotations, Awarded and Sales
// Invoices. Mani's 21 May email asks each of them for the same thing
// (columns, search, filters, sort, pagination, Excel export), so this is
// built once and given a column definition per module rather than three
// near-identical tables.
//
// All the rules live in lib/domain/record-list.ts and are tested there
// without rendering; this file is the presentation.

const PAGE_SIZE = 25;

export function RecordList<T>({
  rows,
  columns,
  isLoading,
  isError,
  onRetry,
  exportName,
  emptyMessage,
  rowKey,
  onRowClick,
  defaultSortKey,
  defaultSortDirection = "desc",
  title,
  initialSearch,
}: {
  rows: T[];
  columns: ListColumn<T>[];
  isLoading?: boolean;
  isError?: boolean;
  onRetry?: () => void;
  exportName: string;
  emptyMessage: string;
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  defaultSortKey: string;
  defaultSortDirection?: SortDirection;
  title?: string;
  /** Seeds the search box once, for the ui_actions that deep-link to a
   *  single record (Phase 72 OPEN_QUOTATION, Phase 83A OPEN_INVOICE).
   *  Read on mount only — the user's own typing is the source of truth
   *  after that, so the box is never locked. */
  initialSearch?: string;
}) {
  const [filters, setFilters] = React.useState<ListFilters>(() =>
    initialSearch ? { ...EMPTY_FILTERS, search: initialSearch } : EMPTY_FILTERS
  );
  const [sortKey, setSortKey] = React.useState(defaultSortKey);
  const [direction, setDirection] = React.useState<SortDirection>(defaultSortDirection);
  const [page, setPage] = React.useState(1);

  function patch(changes: Partial<ListFilters>) {
    setFilters((f) => ({ ...f, ...changes }));
    // Any filter change starts again at page 1 — staying on page 4 of a
    // now-shorter list is how a user concludes their records vanished.
    setPage(1);
  }

  function toggleSort(key: string) {
    if (key === sortKey) {
      setDirection((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setDirection("asc");
    }
  }

  const filtered = React.useMemo(
    () => visibleRows(rows, columns, filters, sortKey, direction),
    [rows, columns, filters, sortKey, direction]
  );
  const pageData = paginate(filtered, page, PAGE_SIZE);

  const options = React.useMemo(
    () => ({
      category: filterOptions(rows, columns, "category"),
      state: filterOptions(rows, columns, "state"),
      client: filterOptions(rows, columns, "client"),
      status: filterOptions(rows, columns, "status"),
    }),
    [rows, columns]
  );

  function handleExport() {
    // The FILTERED, SORTED rows — not the whole store, and not just the
    // visible page.
    // An action column (an Edit button) has nothing to export — without
    // this it becomes a blank, unnamed column in the spreadsheet.
    const exportColumns = columns.filter((c) => c.exportable !== false);
    exportRowsToExcel(
      filtered.map((row) => {
        const flat: Record<string, unknown> = {};
        for (const c of exportColumns) flat[c.key] = c.value(row);
        return flat;
      }),
      exportColumns.map((c) => ({ key: c.key, label: c.label })),
      exportName
    );
  }

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError) return <ErrorState description={`Could not load ${exportName}.`} onRetry={onRetry} />;

  const activeFilterNames = columns.filter((c) => c.filter).map((c) => c.filter!);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-8"
            placeholder="Search…"
            value={filters.search}
            onChange={(e) => patch({ search: e.target.value })}
            aria-label={`Search ${exportName}`}
          />
        </div>

        {activeFilterNames.includes("category") && (
          <select className={`${nativeSelectClass} w-auto`} value={filters.category} onChange={(e) => patch({ category: e.target.value })} aria-label="Filter by category">
            <option value="">All categories</option>
            {options.category.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        )}
        {activeFilterNames.includes("status") && (
          <select className={`${nativeSelectClass} w-auto`} value={filters.status} onChange={(e) => patch({ status: e.target.value })} aria-label="Filter by status">
            <option value="">All statuses</option>
            {options.status.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        )}
        {activeFilterNames.includes("state") && (
          <select className={`${nativeSelectClass} w-auto`} value={filters.state} onChange={(e) => patch({ state: e.target.value })} aria-label="Filter by state">
            <option value="">All states</option>
            {options.state.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        )}
        {activeFilterNames.includes("client") && (
          <select className={`${nativeSelectClass} w-auto`} value={filters.client} onChange={(e) => patch({ client: e.target.value })} aria-label="Filter by client">
            <option value="">All clients</option>
            {options.client.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        )}

        <div className="flex items-end gap-1">
          <label className="text-xs text-muted-foreground">
            From
            <Input type="date" className="mt-1" value={filters.dateFrom} onChange={(e) => patch({ dateFrom: e.target.value })} aria-label="Filter from date" />
          </label>
          <label className="text-xs text-muted-foreground">
            To
            <Input type="date" className="mt-1" value={filters.dateTo} onChange={(e) => patch({ dateTo: e.target.value })} aria-label="Filter to date" />
          </label>
        </div>

        {hasActiveFilter(filters) && (
          <Button variant="ghost" size="sm" onClick={() => { setFilters(EMPTY_FILTERS); setPage(1); }} aria-label="Clear filters">
            <X size={14} /> Clear
          </Button>
        )}
        <Button variant="outline" size="sm" onClick={handleExport} disabled={filtered.length === 0} aria-label="Export to Excel">
          <Download size={14} /> Export to Excel
        </Button>
      </div>

      <p className="mb-2 text-xs text-muted-foreground">
        {title ? `${title} — ` : ""}
        {pageData.total === 0
          ? "No records match"
          : `Showing ${pageData.from}–${pageData.to} of ${pageData.total}`}
        {hasActiveFilter(filters) && rows.length !== pageData.total ? ` (filtered from ${rows.length})` : ""}
      </p>

      {/* Wide tables scroll inside their own box so the page never scrolls
          sideways on a 360px phone. */}
      <div className="overflow-x-auto rounded-[var(--radius-control)] border border-border">
        <table className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="border-b border-border bg-surface-muted">
              {columns.map((c) => (
                <th key={c.key} className={`px-3 py-2 text-left font-medium ${c.numeric ? "text-right" : ""}`}>
                  <button
                    type="button"
                    onClick={() => toggleSort(c.key)}
                    className="inline-flex items-center gap-1 hover:text-accent"
                    aria-label={`Sort by ${c.label}`}
                  >
                    {c.label}
                    {sortKey === c.key && (direction === "asc" ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pageData.rows.map((row) => (
              <tr
                key={rowKey(row)}
                className={`border-b border-border last:border-b-0 ${onRowClick ? "cursor-pointer hover:bg-surface-muted" : ""}`}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
              >
                {columns.map((c) => (
                  <td key={c.key} className={`px-3 py-2 ${c.numeric ? "text-right" : ""}`}>
                    {c.render ? c.render(row) : String(c.value(row) ?? "")}
                  </td>
                ))}
              </tr>
            ))}
            {pageData.rows.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-3 py-6 text-center text-sm text-muted-foreground">
                  {hasActiveFilter(filters) ? "No records match these filters." : emptyMessage}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {pageData.pageCount > 1 && (
        <div className="mt-3 flex items-center justify-between">
          <Button variant="outline" size="sm" onClick={() => setPage(pageData.page - 1)} disabled={pageData.page <= 1}>
            Previous
          </Button>
          <span className="text-xs text-muted-foreground">
            Page {pageData.page} of {pageData.pageCount}
          </span>
          <Button variant="outline" size="sm" onClick={() => setPage(pageData.page + 1)} disabled={pageData.page >= pageData.pageCount}>
            Next
          </Button>
        </div>
      )}
    </div>
  );
}
