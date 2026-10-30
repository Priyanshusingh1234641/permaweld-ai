"use client";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { nativeSelectClass } from "@/components/shared/form-field";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { DataTable } from "@/components/shared/data-table";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useClientList, useClientProfile } from "@/hooks/use-client-profile";
import { formatInr, formatNumber } from "@/lib/utils/format";
import { Customer360Section } from "@/components/customer/customer-360-section";

// Port of web/src/pages/ClientProfile.tsx, closing an accidental gap from
// Batch 2. FULL_MIGRATION_AUDIT.md confirmed there is no customer
// list/CRUD anywhere in this codebase — this is a single-client lookup
// only, named "Customer Lookup" per your preference, not a fabricated
// CRM. Backend gate: requireRole("md") on server/src/routes/client.routes.ts.
function CustomerLookupContent() {
  usePageHeader("Customer Lookup", "Complete sales, billing, and tender history for a client");
  const clients = useClientList();
  // Phase 72 — OPEN_CUSTOMER ui_action support: a "?customer=<display_name>"
  // query param (built by lib/actions/action-registry.ts from a VERIFIED
  // identity's own display_name) pre-selects that client on arrival, so
  // "ABC Engineers ka outstanding batao" → clicking "Open customer" lands
  // directly on that customer's profile instead of a blank picker. Read
  // once on mount only (the dropdown's own onChange remains the one source
  // of truth after that) — this never fights a later manual selection.
  const searchParams = useSearchParams();
  const [selected, setSelected] = React.useState(() => searchParams.get("customer") ?? "");
  const profile = useClientProfile(selected || undefined);

  return (
    // UI-match pass (app-wide rollout, batch 3) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; the Phase 72 OPEN_CUSTOMER pre-select wiring above is
    // untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      {clients.isLoading && <CardSkeleton />}
      {clients.isError && <ErrorState description="Could not load the client list." onRetry={() => clients.refetch()} />}
      {clients.data && (
        <select className={`${nativeSelectClass} max-w-md`} value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">Select a client…</option>
          {clients.data.clients.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      )}

      {profile.isLoading && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <CardSkeleton key={i} />
          ))}
        </div>
      )}
      {profile.isError && <ErrorState description="Could not load this client's profile." onRetry={() => profile.refetch()} />}

      {profile.data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard label="Sales Revenue" value={formatInr(profile.data.sales_revenue)} tone="success" />
            <MetricCard label="Billed / Collected" value={`${formatInr(profile.data.billed)} / ${formatInr(profile.data.collected)}`} />
            <MetricCard label="Tenders" value={`${formatNumber(profile.data.tender_count)} (${formatInr(profile.data.tender_value)})`} tone="warning" />
            <MetricCard label="Outstanding" value={formatInr(profile.data.outstanding)} tone={profile.data.outstanding > 0 ? "danger" : "success"} />
          </div>

          {profile.data.sales_history.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Sales History</CardTitle>
              </CardHeader>
              <CardContent>
                <DataTable rows={profile.data.sales_history} searchable />
              </CardContent>
            </Card>
          )}

          {profile.data.billing_history.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Billing History</CardTitle>
              </CardHeader>
              <CardContent>
                <DataTable rows={profile.data.billing_history} searchable />
              </CardContent>
            </Card>
          )}

          {profile.data.tenders.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Tenders</CardTitle>
              </CardHeader>
              <CardContent>
                <DataTable rows={profile.data.tenders} searchable />
              </CardContent>
            </Card>
          )}
        </>
      )}

      {selected && <Customer360Section clientName={selected} />}
    </div>
  );
}

export default function CustomerLookupPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <CustomerLookupContent />
    </RequireRole>
  );
}

export { CustomerLookupContent };
