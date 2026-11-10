"use client";
import * as React from "react";
import { Upload, FileSpreadsheet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge, StockFreshnessBadge } from "@/components/ui/badge";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import {
  useLatestStockManagerReport,
  useStockManagerDispatch,
  useUploadStockManagerReportMutation,
} from "@/hooks/use-stock-manager-reports";
import { describeError } from "@/lib/utils/error";
import { formatNumber } from "@/lib/utils/format";

// MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — the "upload
// page" (desk4/md, same STOCK_ROLES gate this page's own parent tab
// already enforces) and the "dispatch view" (open to every desk that
// can reach this tab), both named explicitly in the task. Links to
// Tally invoices only where tally_link_confirmed is real (see
// agent_core/stock_manager_reports/tally_link.py) — never presented as
// linked just because a voucher number was derivable.

function UploadCard() {
  const latest = useLatestStockManagerReport();
  const uploadMutation = useUploadStockManagerReportMutation();
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) uploadMutation.mutate(file);
    e.target.value = "";
  }

  return (
    <Card>
      <CardContent className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="size-4 text-muted-foreground" />
            <p className="text-sm font-semibold text-foreground">Daily stock &amp; dispatch report</p>
          </div>
          {latest.data?.freshness && (
            <StockFreshnessBadge status={latest.data.freshness.status} label={latest.data.freshness.label} />
          )}
        </div>

        {latest.isLoading && <CardSkeleton />}
        {latest.data?.available && latest.data.report && (
          <p className="text-xs text-muted-foreground">
            {latest.data.report.source_file_name} — {latest.data.report.item_count} stock items, uploaded by{" "}
            {latest.data.report.uploaded_by ?? "unknown"}.
          </p>
        )}
        {latest.data && !latest.data.available && (
          <p className="text-xs text-muted-foreground">No stock manager report has been received yet.</p>
        )}

        <input ref={fileInputRef} type="file" accept=".xlsx" className="hidden" onChange={handleFileChange} />
        <Button size="sm" variant="outline" onClick={() => fileInputRef.current?.click()} disabled={uploadMutation.isPending}>
          <Upload className="mr-1.5 size-3.5" />
          {uploadMutation.isPending ? "Uploading..." : "Upload today's report"}
        </Button>

        {uploadMutation.isError && <p className="text-xs text-danger">{describeError(uploadMutation.error).description}</p>}
        {uploadMutation.isSuccess && (
          <p className="text-xs text-success">
            Ingested {uploadMutation.data.report_date}: {uploadMutation.data.stock_item_count} stock items (
            {uploadMutation.data.stock_unresolved_count} unresolved), {uploadMutation.data.dispatch_new} new dispatch row(s).
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function DispatchTable() {
  const dispatch = useStockManagerDispatch();

  if (dispatch.isLoading) return <CardSkeleton />;
  if (dispatch.isError || !dispatch.data) {
    return <ErrorState description="Could not load dispatch data." onRetry={() => dispatch.refetch()} />;
  }

  const rows = [...dispatch.data.rows].sort((a, b) => (a.inv_date < b.inv_date ? 1 : -1)).slice(0, 100);

  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No dispatch rows yet — upload a report above.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full text-xs">
        <thead className="bg-surface-muted text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">Date</th>
            <th className="px-3 py-2 text-left font-medium">Inv. No.</th>
            <th className="px-3 py-2 text-left font-medium">Customer</th>
            <th className="px-3 py-2 text-left font-medium">Destination</th>
            <th className="px-3 py-2 text-left font-medium">Product</th>
            <th className="px-3 py-2 text-left font-medium">Qty</th>
            <th className="px-3 py-2 text-left font-medium">Transporter</th>
            <th className="px-3 py-2 text-left font-medium">Tally link</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.inv_date}-${row.inv_no}`} className="border-t border-border">
              <td className="px-3 py-2 tabular-nums text-foreground">{row.inv_date}</td>
              <td className="px-3 py-2 text-foreground">{row.inv_no}</td>
              <td className="px-3 py-2 text-foreground">{row.customer}</td>
              <td className="px-3 py-2 text-muted-foreground">{row.destination ?? "—"}</td>
              <td className="max-w-[220px] truncate px-3 py-2 text-foreground" title={row.product_raw}>
                {row.product_raw}
                {row.needs_review && (
                  <Badge variant="warning" className="ml-1.5">
                    Review
                  </Badge>
                )}
              </td>
              <td className="px-3 py-2 tabular-nums text-foreground">{row.qty_raw}</td>
              <td className="px-3 py-2 text-muted-foreground">{row.transporter ?? "—"}</td>
              <td className="px-3 py-2">
                {row.tally_link_confirmed ? (
                  <Badge variant="success" title={row.tally_voucher_no}>
                    {row.tally_voucher_no}
                  </Badge>
                ) : (
                  <Badge variant="neutral" title="Derived but not found among ingested Tally sales vouchers">
                    Not linked
                  </Badge>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="border-t border-border px-3 py-2 text-xs text-muted-foreground">
        Showing the {formatNumber(rows.length)} most recent of {formatNumber(dispatch.data.count)} dispatch row(s).
      </p>
    </div>
  );
}

export function StockManagerDispatchPanel() {
  return (
    <div className="space-y-4">
      <UploadCard />
      <DispatchTable />
    </div>
  );
}
