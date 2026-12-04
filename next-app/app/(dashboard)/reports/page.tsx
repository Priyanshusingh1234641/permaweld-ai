"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { SendStockReport } from "@/components/reports/send-stock-report";
import { ReportCard } from "@/components/reports/report-card";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";

// Port of web/src/pages/Reports.tsx — md-only
// (server/src/routes/reports.routes.ts). Every download is a real,
// server-generated PDF; nothing fabricated client-side.
function ReportsContent() {
  usePageHeader("Reports", "Generate PDF business reports");

  return (
    // UI-match pass (app-wide rollout, batch 2) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; report generation/download logic below is untouched.
    <div className="ai-workspace">
      {/* Added 2026-12-04 — freshness badge only: these are static,
          server-generated PDF downloads (no interactive period range
          possible without touching each report's own generation
          pipeline, out of scope here). */}
      <div className="mb-4">
        <DataFreshnessBadge />
      </div>
      <SendStockReport />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <ReportCard title="Full Business Report" description="Sales, Billing, Tender, and Stock — complete snapshot" path="/api/reports/full" filename="Permaweld_Full_Report.pdf" />
        <ReportCard title="Stock Report" description="Category-wise stock levels and alerts" path="/api/reports/stock" filename="Permaweld_Stock_Report.pdf" />
        <ReportCard title="Dispatch Report" description="Recent dispatch activity" path="/api/reports/dispatch" filename="Permaweld_Dispatch_Report.pdf" />
        <ReportCard title="Billing Report" description="Invoices, payments, and outstanding" path="/api/reports/billing" filename="Permaweld_Billing_Report.pdf" />
        <ReportCard title="Monthly Report" description="Current month's business summary" path="/api/reports/monthly" filename="Permaweld_Monthly_Report.pdf" />
      </div>
    </div>
  );
}

export default function ReportsPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <ReportsContent />
    </RequireRole>
  );
}
