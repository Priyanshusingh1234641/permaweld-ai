"use client";
import * as React from "react";
import { Upload, FileSpreadsheet, AlertTriangle, CheckCircle2, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { useSalesImportPreviewMutation, useSalesImportCommitMutation } from "@/hooks/use-sales-import";
import { describeError } from "@/lib/utils/error";
import type { SalesImportRow, SalesImportSheet } from "@/types/sales-import";

// Stock module -> Sales tab -> "Import Sales/Dispatch Excel" (Phase 98).
// Two real, separate server calls — preview (read-only) then commit
// (re-validates the SAME file fresh server-side, never trusts this
// preview) — matching the explicit "require explicit confirmation before
// writing" requirement. Every number shown after commit comes directly
// from the server's own real result, never estimated here.

const STATUS_BADGE: Record<SalesImportRow["status"], { label: string; variant: "success" | "neutral" | "warning" | "danger" }> = {
  new: { label: "New", variant: "success" },
  duplicate: { label: "Duplicate", variant: "neutral" },
  conflict: { label: "Conflict", variant: "warning" },
  rejected: { label: "Rejected", variant: "danger" },
  skipped: { label: "Skipped", variant: "neutral" },
};

const MAX_ROWS_SHOWN = 50;

function toCsv(rows: { sheet: string; row: SalesImportRow }[]): string {
  const header = "Sheet,Row,Status,Reasons,Date,Client,Product,Quantity,Rate,Voucher No\n";
  const lines = rows.map(({ sheet, row }) => {
    const d = row.data;
    const fields = [
      sheet,
      String(row.row_number),
      row.status,
      row.reasons.join("; "),
      d?.date ?? "",
      d?.client_name ?? "",
      d?.product ?? "",
      d ? String(d.quantity) : "",
      d ? String(d.rate) : "",
      d?.voucher_no ?? "",
    ];
    return fields.map((f) => `"${String(f).replace(/"/g, '""')}"`).join(",");
  });
  return header + lines.join("\n");
}

function downloadCsv(filename: string, csv: string) {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// Shows the REAL server response whenever one exists (describeError()
// already extracts a FastAPI {"detail": "..."} or Express {"error": "..."}
// message correctly). When the response body isn't JSON at all (e.g. the
// proxy route itself doesn't exist yet and Express's own default 404/500
// HTML page is returned instead of this feature's JSON error contract),
// describeError()'s own fallback text alone drops the one piece of real
// information still available — the HTTP status — so it's always shown
// alongside it here, giving the user something concrete to report.
function UploadError({ error }: { error: unknown }) {
  const { title, description } = describeError(error);
  return (
    <p className="flex items-start gap-1.5 text-sm text-danger">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" />
      <span>
        {title}: {description}
      </span>
    </p>
  );
}

function ExcludedSheetNotice({ sheet }: { sheet: SalesImportSheet }) {
  return (
    <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3 text-sm">
      <p className="font-medium text-foreground">{sheet.sheet_name}: not imported</p>
      <p className="mt-1 text-xs text-muted-foreground">{sheet.excluded_reason}</p>
    </div>
  );
}

function SheetMappingError({ sheet }: { sheet: SalesImportSheet }) {
  return (
    <div className="rounded-[var(--radius-control)] border border-danger/30 bg-danger-soft/40 p-3 text-sm">
      <p className="flex items-center gap-1.5 font-medium text-danger">
        <AlertTriangle className="size-4" /> {sheet.sheet_name}: column mapping could not be determined
      </p>
      {sheet.missing_required && sheet.missing_required.length > 0 && (
        <p className="mt-1 text-xs text-muted-foreground">
          Missing required column(s): <span className="font-medium text-foreground">{sheet.missing_required.join(", ")}</span>. Detected
          headers: {sheet.headers.join(", ") || "(none)"}
        </p>
      )}
      {sheet.ambiguous && Object.keys(sheet.ambiguous).length > 0 && (
        <div className="mt-1 text-xs text-muted-foreground">
          Ambiguous column(s) — more than one header could mean the same field, so nothing was guessed:
          <ul className="ml-4 list-disc">
            {Object.entries(sheet.ambiguous).map(([field, raws]) => (
              <li key={field}>
                <span className="font-medium text-foreground">{field}</span>: {raws.join(" / ")}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function RowsTable({ sheetName, rows, rowCount }: { sheetName: string; rows: SalesImportRow[]; rowCount?: number }) {
  const shown = rows.slice(0, MAX_ROWS_SHOWN);
  return (
    <div className="overflow-x-auto rounded-[var(--radius-control)] border border-border">
      <table className="w-full text-left text-xs">
        <thead className="bg-surface-muted text-muted-foreground">
          <tr>
            <th className="p-2">Row</th>
            <th className="p-2">Status</th>
            <th className="p-2">Date</th>
            <th className="p-2">Client</th>
            <th className="p-2">Product</th>
            <th className="p-2">Qty</th>
            <th className="p-2">Rate</th>
            <th className="p-2">Voucher No</th>
            <th className="p-2">Reason</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => {
            const badge = STATUS_BADGE[r.status];
            return (
              <tr key={`${sheetName}-${r.row_number}`} className="border-t border-border">
                <td className="p-2 tabular-nums text-muted-foreground">{r.row_number}</td>
                <td className="p-2">
                  <Badge variant={badge.variant}>{badge.label}</Badge>
                </td>
                <td className="p-2">{r.data?.date ?? "—"}</td>
                <td className="p-2">{r.data?.client_name ?? "—"}</td>
                <td className="p-2">{r.data?.product ?? "—"}</td>
                <td className="p-2 tabular-nums">{r.data?.quantity_display ?? r.data?.quantity ?? "—"}</td>
                <td className="p-2 tabular-nums">{r.data?.rate_flagged_for_review ? "— (no rate in source)" : r.data?.rate ?? "—"}</td>
                <td className="p-2">{r.data?.voucher_no || "—"}</td>
                <td className="p-2 text-muted-foreground">{r.reasons.join("; ") || "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {rowCount !== undefined && rowCount > shown.length && (
        <p className="border-t border-border p-2 text-xs text-muted-foreground">
          Showing first {shown.length} of {rowCount} rows.
        </p>
      )}
    </div>
  );
}

export function SalesImportPanel() {
  const [file, setFile] = React.useState<File | null>(null);
  const preview = useSalesImportPreviewMutation();
  const commit = useSalesImportCommitMutation();

  function handleFileChange(f: File | null) {
    setFile(f);
    preview.reset();
    commit.reset();
  }

  async function handlePreview() {
    if (!file) return;
    try {
      await preview.mutateAsync(file);
    } catch {
      // surfaced via preview.error below
    }
  }

  async function handleConfirm() {
    if (!file) return;
    try {
      await commit.mutateAsync(file);
    } catch {
      // surfaced via commit.error below
    }
  }

  function handleReset() {
    setFile(null);
    preview.reset();
    commit.reset();
  }

  function handleDownloadRejected(sheets: SalesImportSheet[]) {
    const flagged: { sheet: string; row: SalesImportRow }[] = [];
    for (const sheet of sheets) {
      for (const row of sheet.rows) {
        if (row.status === "rejected" || row.status === "conflict") flagged.push({ sheet: sheet.sheet_name, row });
      }
    }
    downloadCsv("sales-import-rejected-rows.csv", toCsv(flagged));
  }

  const canConfirm = preview.data && !commit.data && preview.data.sheets.some((s) => s.mapping_ok) && preview.data.totals.new > 0;

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-3 p-5">
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">Import Sales/Dispatch Excel</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Upload a .xlsx or .xls workbook of sales/dispatch records. Only genuinely new rows are imported — existing records
              are never changed, and a row already recorded (by voucher number or by matching client/date/product/quantity/rate)
              is skipped as a duplicate. A voucher number that already exists with different details is flagged as a conflict for
              review, never auto-updated.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <label className="flex cursor-pointer items-center gap-2 rounded-[var(--radius-control)] border border-dashed border-border bg-surface-muted/40 px-4 py-3 text-sm text-muted-foreground hover:border-accent">
              <Upload className="size-4" />
              {file ? file.name : "Select or drag a .xlsx/.xls file"}
              <input
                type="file"
                accept=".xlsx,.xls"
                aria-label="Sales/Dispatch Excel file"
                className="hidden"
                onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
              />
            </label>
            <Button onClick={handlePreview} disabled={!file || preview.isPending || Boolean(commit.data)}>
              {preview.isPending ? "Reading workbook…" : "Preview"}
            </Button>
            {(preview.data || commit.data) && (
              <Button variant="outline" onClick={handleReset}>
                Start Over
              </Button>
            )}
          </div>

          {preview.error && <UploadError error={preview.error} />}
        </CardContent>
      </Card>

      {preview.data && !commit.data && (
        <Card>
          <CardContent className="space-y-4 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <FileSpreadsheet className="size-4 text-accent" />
              <span className="text-sm font-medium text-foreground">Preview — nothing has been saved yet</span>
            </div>
            <div className="flex flex-wrap gap-2 text-xs">
              <Badge variant="neutral">{preview.data.totals.total_rows} total rows</Badge>
              <Badge variant="success">{preview.data.totals.new} new</Badge>
              <Badge variant="neutral">{preview.data.totals.duplicate} duplicates</Badge>
              <Badge variant="warning">{preview.data.totals.conflict} conflicts</Badge>
              <Badge variant="danger">{preview.data.totals.rejected} rejected</Badge>
              {Boolean(preview.data.totals.skipped) && <Badge variant="neutral">{preview.data.totals.skipped} skipped (separator rows)</Badge>}
            </div>

            {preview.data.sheets.map((sheet) =>
              sheet.excluded ? (
                <ExcludedSheetNotice key={sheet.sheet_name} sheet={sheet} />
              ) : sheet.mapping_ok ? (
                <div key={sheet.sheet_name} className="space-y-2">
                  <p className="text-xs font-semibold tracking-wide text-muted-foreground">
                    Sheet: {sheet.sheet_name} ({sheet.row_count ?? sheet.rows.length} rows)
                  </p>
                  <RowsTable sheetName={sheet.sheet_name} rows={sheet.rows} rowCount={sheet.row_count} />
                </div>
              ) : (
                <SheetMappingError key={sheet.sheet_name} sheet={sheet} />
              )
            )}

            <div className="flex items-center gap-2 border-t border-border pt-3">
              <Button onClick={handleConfirm} disabled={!canConfirm || commit.isPending}>
                {commit.isPending ? "Importing…" : `Confirm Import (${preview.data.totals.new} new rows)`}
              </Button>
              {!canConfirm && preview.data.totals.new === 0 && (
                <p className="text-xs text-muted-foreground">No genuinely new rows to import.</p>
              )}
            </div>
            {commit.error && <UploadError error={commit.error} />}
          </CardContent>
        </Card>
      )}

      {commit.data && (
        <Card className="border-success/30">
          <CardContent className="space-y-3 p-5">
            <p className="flex items-center gap-1.5 text-sm font-semibold text-success">
              <CheckCircle2 className="size-4" /> Import complete
            </p>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div>
                <p className="text-xs tracking-wide text-muted-foreground">Total rows</p>
                <p className="text-lg font-semibold tabular-nums text-foreground">{commit.data.summary.total_rows}</p>
              </div>
              <div>
                <p className="text-xs tracking-wide text-muted-foreground">New imported</p>
                <p className="text-lg font-semibold tabular-nums text-success">{commit.data.summary.new_inserted}</p>
              </div>
              <div>
                <p className="text-xs tracking-wide text-muted-foreground">Duplicates skipped</p>
                <p className="text-lg font-semibold tabular-nums text-foreground">{commit.data.summary.duplicates_skipped}</p>
              </div>
              <div>
                <p className="text-xs tracking-wide text-muted-foreground">Conflicts</p>
                <p className="text-lg font-semibold tabular-nums text-warning">{commit.data.summary.conflicts}</p>
              </div>
              <div>
                <p className="text-xs tracking-wide text-muted-foreground">Rejected</p>
                <p className="text-lg font-semibold tabular-nums text-danger">{commit.data.summary.rejected}</p>
              </div>
              <div>
                <p className="text-xs tracking-wide text-muted-foreground">Pending dispatch review</p>
                <p className="text-lg font-semibold tabular-nums text-foreground">{commit.data.summary.dispatch_candidates_created}</p>
              </div>
              {Boolean(commit.data.summary.skipped) && (
                <div>
                  <p className="text-xs tracking-wide text-muted-foreground">Skipped (separator rows)</p>
                  <p className="text-lg font-semibold tabular-nums text-foreground">{commit.data.summary.skipped}</p>
                </div>
              )}
            </div>

            {(commit.data.summary.rejected > 0 || commit.data.summary.conflicts > 0) && (
              <Button variant="outline" size="sm" onClick={() => handleDownloadRejected(commit.data!.sheets)}>
                <Download className="mr-1.5 size-3.5" />
                Download rejected/conflict rows (CSV)
              </Button>
            )}

            <Button variant="outline" onClick={handleReset}>
              Import Another File
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
