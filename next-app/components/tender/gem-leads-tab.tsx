"use client";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Link2 } from "lucide-react";
import { useGemLeads, useMarkGemLeadReviewedMutation } from "@/hooks/use-gem-extension";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension. Tenders a human
// spotted on a GeM page and sent over via the "Send to Permaweld"
// button — a lightweight lead, never auto-tracked; a human decides
// here whether to actually create a tender from it (via New Tender or
// the Tender Parser).
export function GemLeadsTab() {
  const leads = useGemLeads();
  const markReviewed = useMarkGemLeadReviewedMutation();

  if (leads.isLoading) return <SectionSkeleton rows={2} />;
  if (leads.isError) return <ErrorState description="Could not load GeM leads." onRetry={() => leads.refetch()} />;
  if (!leads.data || leads.data.leads.length === 0) {
    return <EmptyState icon={Link2} title="No GeM leads yet" description="Use the Chrome extension on a GeM bid page to send one here." />;
  }

  return (
    <div className="space-y-3">
      {leads.data.leads.map((lead) => (
        <Card key={lead.lead_id}>
          <CardContent className="space-y-1.5 p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs text-foreground">{lead.offer_no}</span>
              <Badge variant={lead.status === "new" ? "warning" : "neutral"}>{lead.status}</Badge>
            </div>
            <p className="text-sm font-medium text-foreground">{lead.client_name}</p>
            {lead.items_summary && <p className="text-xs text-muted-foreground">{lead.items_summary}</p>}
            <div className="flex items-center justify-between gap-2">
              {lead.link && (
                <a href={lead.link} target="_blank" rel="noreferrer" className="text-xs text-accent underline">
                  Open on GeM
                </a>
              )}
              {lead.status === "new" && (
                <Button size="sm" variant="outline" onClick={() => markReviewed.mutate(lead.lead_id)} disabled={markReviewed.isPending}>
                  Mark reviewed
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
