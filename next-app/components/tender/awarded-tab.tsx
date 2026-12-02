"use client";
import * as React from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DataTable } from "@/components/shared/data-table";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { AddAwardedTab } from "@/components/tender/add-awarded-tab";
import { useAwardedTenders } from "@/hooks/use-tender";

// Port of web/src/pages/Tender.tsx's AwardedListTab.
function AwardedListTab() {
  const { data, isLoading, isError, refetch } = useAwardedTenders();

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError) return <ErrorState description="Could not load awarded orders." onRetry={() => refetch()} />;

  const rows = data?.rows ?? [];
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No awarded orders yet. Add from &quot;Add Awarded&quot; tab.</p>;
  }

  const totalValue = rows.reduce((s, r) => s + (Number(r.awarded_value) || 0), 0);
  const productCount = rows.filter((r) => r.category === "Product").length;

  const displayRows = rows.map((a) => ({
    "Offer No": a.offer_no,
    Category: a.category,
    Client: a.client_name,
    State: a.state || "-",
    "PO No": a.po_no || "-",
    Value: formatInr(Number(a.awarded_value) || 0),
    "PO Date": a.po_date,
    // Mani's email asks every list to show who created the record. It was
    // never stored before this pass, so older rows show "-".
    "Created By": (a as unknown as { created_by?: string }).created_by || "-",
  }));

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <MetricCard label="Total Awarded" value={rows.length} tone="success" />
        <MetricCard label="Total Value" value={formatInr(totalValue)} />
        <MetricCard label="Products" value={productCount} tone="warning" />
      </div>
      <DataTable rows={displayRows} />
    </div>
  );
}

export function AwardedTab() {
  return (
    <Tabs defaultValue="list">
      <TabsList>
        <TabsTrigger value="list">Awarded List</TabsTrigger>
        <TabsTrigger value="add">Add Awarded</TabsTrigger>
      </TabsList>
      <TabsContent value="list">
        <AwardedListTab />
      </TabsContent>
      <TabsContent value="add">
        <AddAwardedTab />
      </TabsContent>
    </Tabs>
  );
}
