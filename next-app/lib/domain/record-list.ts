import type * as React from "react";

// Shared filter / sort / paginate logic for the three Portal list pages
// (Quotations, Awarded, Sales Invoices) — Mani's 21 May email asks each of
// them for "search, filters (category, date range, state, client, status),
// sort, pagination".
//
// Kept pure and separate from the table component so the rules are
// testable without rendering anything (tests/record-list.test.ts).

export interface ListFilters {
  search: string;
  category: string;
  state: string;
  client: string;
  status: string;
  dateFrom: string;
  dateTo: string;
}

export const EMPTY_FILTERS: ListFilters = {
  search: "",
  category: "",
  state: "",
  client: "",
  status: "",
  dateFrom: "",
  dateTo: "",
};

export type SortDirection = "asc" | "desc";

export interface ListColumn<T> {
  key: string;
  label: string;
  /** The display string. Also what search and export use, so what the
   *  user sees is what they can search for. */
  value: (row: T) => string | number;
  /** Set for columns that hold money, so they sort numerically and align
   *  right rather than sorting "9" after "10". */
  numeric?: boolean;
  /** Which filter this column feeds, if any. */
  filter?: "category" | "state" | "client" | "status";
  /** The row's date, for the date-range filter and date sorting. */
  isDate?: boolean;
  /** Awarded-edit bug, 2026-12-14 — an ACTION column (an Edit button).
   *  When set, the cell renders this instead of `value()`. `value()` is
   *  still required and still drives search/sort/export, so an action
   *  column returns "" from it and sets `exportable: false`. */
  render?: (row: T) => React.ReactNode;
  /** Default true. An action column sets this false so the Excel export
   *  does not gain a blank, unnamed column. */
  exportable?: boolean;
}

function textOf<T>(row: T, column: ListColumn<T>): string {
  const v = column.value(row);
  return v === null || v === undefined ? "" : String(v);
}

/** Distinct, sorted, blank-free values for a filter dropdown. Derived from
 *  the data rather than hard-coded, so a new state or client appears in
 *  the filter the moment a record uses it. */
export function filterOptions<T>(rows: T[], columns: ListColumn<T>[], which: NonNullable<ListColumn<T>["filter"]>): string[] {
  const column = columns.find((c) => c.filter === which);
  if (!column) return [];
  const seen = new Set<string>();
  for (const row of rows) {
    const value = textOf(row, column).trim();
    if (value && value !== "-") seen.add(value);
  }
  return Array.from(seen).sort((a, b) => a.localeCompare(b));
}

function matchesFilters<T>(row: T, columns: ListColumn<T>[], filters: ListFilters): boolean {
  for (const which of ["category", "state", "client", "status"] as const) {
    const wanted = filters[which];
    if (!wanted) continue;
    const column = columns.find((c) => c.filter === which);
    // A filter with no column behind it must not silently pass everything.
    if (!column) return false;
    if (textOf(row, column).trim() !== wanted) return false;
  }

  if (filters.dateFrom || filters.dateTo) {
    const dateColumn = columns.find((c) => c.isDate);
    if (!dateColumn) return false;
    const value = textOf(row, dateColumn).slice(0, 10);
    // A record with no date can't be shown to satisfy a date range —
    // including it would be a claim we can't support.
    if (!value) return false;
    if (filters.dateFrom && value < filters.dateFrom) return false;
    if (filters.dateTo && value > filters.dateTo) return false;
  }

  const needle = filters.search.trim().toLowerCase();
  if (needle) {
    // Searches exactly what is on screen — every visible column.
    const haystack = columns.map((c) => textOf(row, c)).join(" ").toLowerCase();
    if (!haystack.includes(needle)) return false;
  }
  return true;
}

export function applyFilters<T>(rows: T[], columns: ListColumn<T>[], filters: ListFilters): T[] {
  return rows.filter((row) => matchesFilters(row, columns, filters));
}

export function applySort<T>(rows: T[], columns: ListColumn<T>[], sortKey: string, direction: SortDirection): T[] {
  const column = columns.find((c) => c.key === sortKey);
  if (!column) return rows;
  const sign = direction === "asc" ? 1 : -1;
  // Copy first: sorting the array the caller handed us would mutate React
  // query cache data in place.
  return [...rows].sort((a, b) => {
    if (column.numeric) {
      return (Number(column.value(a)) - Number(column.value(b))) * sign;
    }
    return textOf(a, column).localeCompare(textOf(b, column)) * sign;
  });
}

export interface Page<T> {
  rows: T[];
  page: number;
  pageCount: number;
  total: number;
  from: number;
  to: number;
}

export function paginate<T>(rows: T[], page: number, pageSize: number): Page<T> {
  const total = rows.length;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  // Clamp, so deleting the last row on page 5 doesn't leave the user on a
  // blank page with no way back.
  const current = Math.min(Math.max(1, page), pageCount);
  const start = (current - 1) * pageSize;
  const slice = rows.slice(start, start + pageSize);
  return {
    rows: slice,
    page: current,
    pageCount,
    total,
    from: total === 0 ? 0 : start + 1,
    to: start + slice.length,
  };
}

/** Filter + sort, without paging — this is what Excel export writes, so
 *  the file matches the filtered list rather than only the visible page. */
export function visibleRows<T>(
  rows: T[],
  columns: ListColumn<T>[],
  filters: ListFilters,
  sortKey: string,
  direction: SortDirection
): T[] {
  return applySort(applyFilters(rows, columns, filters), columns, sortKey, direction);
}

export function hasActiveFilter(filters: ListFilters): boolean {
  return Object.values(filters).some((v) => v.trim() !== "");
}
