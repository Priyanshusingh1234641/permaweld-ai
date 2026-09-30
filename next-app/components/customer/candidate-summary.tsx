"use client";
import { useCustomer360 } from "@/hooks/use-customer-360";
import { NOT_AVAILABLE } from "@/types/customer-360";
import { formatInr } from "@/lib/utils/format";

// Phase 30 — lets the reviewer inspect a candidate canonical customer
// before deciding. Reuses Phase 29's useCustomer360 (GET
// /api/customer-identity/360/:id) — no duplicate Customer 360 logic here,
// this only renders a small subset of what that endpoint already returns.
export function CandidateSummary({ canonicalCustomerId, label }: { canonicalCustomerId: string; label: string }) {
  const { data, isLoading, isError } = useCustomer360(canonicalCustomerId);

  if (isLoading) return <p className="text-sm text-muted-foreground">{label}: loading…</p>;
  if (isError || !data || data.status === "NOT_FOUND") {
    return <p className="text-sm text-danger">{label}: could not load this candidate.</p>;
  }

  const sales = data.sales_history !== NOT_AVAILABLE ? data.sales_history : null;

  return (
    <div className="rounded-md border border-border p-3 text-sm">
      <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="font-medium text-foreground">{data.identity?.display_name}</p>
      <p className="mt-1 text-xs text-muted-foreground">Canonical ID: <span className="font-mono">{data.canonical_customer_id}</span></p>
      <p className="text-xs text-muted-foreground">
        Aliases: {data.aliases && data.aliases.length > 0 ? data.aliases.join(", ") : "none yet"}
      </p>
      <p className="text-xs text-muted-foreground">
        Sales history:{" "}
        {sales
          ? `${sales.sales_count ?? 0} transaction(s), ${formatInr(Number(sales.total_sales ?? 0))} total`
          : "NOT AVAILABLE"}
      </p>
      <p className="text-xs text-muted-foreground">Known since: {data.first_seen ?? NOT_AVAILABLE} — Last seen: {data.last_seen ?? NOT_AVAILABLE}</p>
    </div>
  );
}
