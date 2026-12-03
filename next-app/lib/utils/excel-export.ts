import { downloadBlob } from "./download";

// "Excel export of the filtered list" (Mani's 21 May email).
//
// This writes CSV, not a binary .xlsx — there is no spreadsheet library in
// this app's dependencies, and adding one to emit a few columns is not
// worth the weight. Excel opens this directly on a double-click. Two
// details make that actually work rather than almost work:
//
//   1. A UTF-8 BOM. Without it Excel on Windows reads the file as the
//      system codepage, and Indian client names or a "₹" come out as
//      mojibake.
//   2. CRLF line endings, which is what Excel's CSV parser expects.
//
// It is also deliberately the FILTERED, SORTED rows the user is looking
// at — exporting the whole store when someone has narrowed it down to one
// client is not what they asked for.

export const CSV_BOM = "﻿";

/** One cell, escaped. */
export function csvCell(value: unknown): string {
  if (value === null || value === undefined) return "";
  const text = String(value);
  // A leading =, +, - or @ makes Excel treat the cell as a formula, which
  // is both wrong (an offer number like "-02" becomes a number) and a
  // real CSV-injection route. Prefixing a single quote is Excel's own
  // "treat as text" marker.
  const safe = /^[=+\-@]/.test(text) ? `'${text}` : text;
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export function toCsv<T extends Record<string, unknown>>(rows: T[], columns: { key: keyof T & string; label: string }[]): string {
  const header = columns.map((c) => csvCell(c.label)).join(",");
  const body = rows.map((row) => columns.map((c) => csvCell(row[c.key])).join(","));
  return CSV_BOM + [header, ...body].join("\r\n");
}

/** Adds a date so a folder of exports stays sortable and distinguishable. */
export function exportFilename(base: string, date = new Date()): string {
  return `${base}_${date.toISOString().slice(0, 10)}.csv`;
}

export function exportRowsToExcel<T extends Record<string, unknown>>(
  rows: T[],
  columns: { key: keyof T & string; label: string }[],
  baseName: string
): void {
  const csv = toCsv(rows, columns);
  downloadBlob(new Blob([csv], { type: "text/csv;charset=utf-8;" }), exportFilename(baseName));
}
