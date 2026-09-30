"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/shared/data-table";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { useCustomer360, useCustomerIdentityLookup } from "@/hooks/use-customer-360";
import { NOT_AVAILABLE } from "@/types/customer-360";

// Phase 29 — Customer 360 / AI Context view. Additive to the existing
// Customer Lookup page (never replaces the sales/billing/tender sections
// above, which read from a different, older endpoint). Every value here
// traces back to agent_core.customer_identity.customer_360.build_customer_360
// — this component only renders it, it computes nothing.
function DataBadge({ value }: { value: unknown }) {
  if (value === NOT_AVAILABLE) return <Badge variant="quality-low">NOT AVAILABLE</Badge>;
  if (Array.isArray(value) && value.length === 0) return <Badge variant="quality-medium">INSUFFICIENT DATA</Badge>;
  return <Badge variant="quality-high">REAL DATA</Badge>;
}

export function Customer360Section({ clientName }: { clientName: string }) {
  const identity = useCustomerIdentityLookup(clientName);
  const canonicalId = identity.data?.status === "VERIFIED" ? identity.data.canonical_customer_id : null;
  const c360 = useCustomer360(canonicalId);

  if (identity.isLoading) return <CardSkeleton />;
  if (identity.isError) return <ErrorState description="Could not resolve this customer's identity." onRetry={() => identity.refetch()} />;

  if (identity.data && identity.data.status !== "VERIFIED") {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Customer 360 / AI Context</CardTitle>
        </CardHeader>
        <CardContent>
          <Badge variant="warning">
            {identity.data.status === "UNMATCHED" ? "NOT AVAILABLE" : "REVIEW REQUIRED"}
          </Badge>
          <p className="mt-2 text-sm text-muted-foreground">
            {identity.data.status === "UNMATCHED"
              ? "This name has never been resolved into a canonical customer identity yet."
              : "This customer name is a possible match to an existing canonical customer and is pending MD review — see Customer Identity Review."}
          </p>
        </CardContent>
      </Card>
    );
  }

  if (c360.isLoading) return <CardSkeleton />;
  if (c360.isError) return <ErrorState description="Could not load this customer's 360 view." onRetry={() => c360.refetch()} />;
  if (!c360.data || c360.data.status === "NOT_FOUND") return null;

  const data = c360.data;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Customer Identity</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          <div>Canonical ID: <span className="font-mono">{data.canonical_customer_id}</span></div>
          <div>Display name: {data.identity?.display_name}</div>
          <div>Match method: {data.identity?.match_method} (confidence {data.identity?.match_confidence})</div>
          <div>Aliases: {data.aliases && data.aliases.length > 0 ? data.aliases.join(", ") : <Badge variant="quality-low">NOT AVAILABLE</Badge>}</div>
          <div>First seen: {data.first_seen} — Last seen: {data.last_seen}</div>
          <div className="flex items-center gap-2">Available categories: <DataBadge value={data.available_categories} /> {Array.isArray(data.available_categories) && data.available_categories.join(", ")}</div>
          {data.unresolved_reviews && data.unresolved_reviews.count > 0 && (
            <Badge variant="warning">{data.unresolved_reviews.count} pending review candidate(s)</Badge>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Products Purchased</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable rows={(data.products_purchased ?? []) as unknown as Record<string, unknown>[]} searchable emptyLabel="No product-level history available." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Complete Timeline</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable
            rows={(data.historical_activity_timeline ?? []) as unknown as Record<string, unknown>[]}
            columns={["event_date", "event_type", "source", "amount", "product", "source_reference"]}
            searchable
            emptyLabel="No historical events found for this customer."
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>AI Recommendations, Feedback &amp; Outcomes</CardTitle>
        </CardHeader>
        <CardContent>
          <DataTable
            rows={(data.learning_history?.recommendations ?? []) as unknown as Record<string, unknown>[]}
            columns={["first_observed_at", "category", "summary", "feedback_status", "outcome_status", "evaluation_status"]}
            searchable
            emptyLabel="No AI recommendations have been made for this customer yet."
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Data Availability</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">{data.data_completeness_note}</CardContent>
      </Card>
    </div>
  );
}
