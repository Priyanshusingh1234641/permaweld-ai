"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useBusinessPatternIntelligence, useCustomerPatternIntelligence } from "@/hooks/use-pattern-intelligence";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { PatternCard } from "./pattern-card";
import { Reveal } from "@/components/motion/stagger";
import { BarChart3 } from "lucide-react";

export function PatternIntelligenceView() {
  usePageHeader("Pattern Intelligence", "Factual business and customer patterns observed from existing data — never a prediction or score");
  const business = useBusinessPatternIntelligence();

  const [customerIdInput, setCustomerIdInput] = React.useState("");
  const [lookupId, setLookupId] = React.useState<string | null>(null);
  const customer = useCustomerPatternIntelligence(lookupId);

  return (
    <div className="space-y-8">
      <section className="space-y-4">
        <h2 className="text-sm font-semibold text-muted-foreground">Business Patterns</h2>
        {business.isLoading && <CardSkeleton variant="shimmer" />}
        {business.isError && <ErrorState description="Could not load business pattern intelligence." onRetry={() => business.refetch()} />}
        {business.data && business.data.patterns.length === 0 && (
          <EmptyState icon={BarChart3} title="No business patterns available" description="Not enough real data exists yet to compute any pattern." />
        )}
        {business.data && business.data.patterns.length > 0 && (
          <div className="space-y-4">
            {business.data.patterns.map((p, i) => (
              <Reveal key={p.pattern_id} index={i}>
                <PatternCard pattern={p} />
              </Reveal>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <h2 className="text-sm font-semibold text-muted-foreground">Customer Patterns</h2>
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            setLookupId(customerIdInput.trim() || null);
          }}
        >
          <div className="space-y-1.5">
            <Label htmlFor="pattern-customer-id">Canonical customer id</Label>
            <Input
              id="pattern-customer-id"
              value={customerIdInput}
              onChange={(e) => setCustomerIdInput(e.target.value)}
              placeholder="cust_..."
              className="w-64"
            />
          </div>
          <Button type="submit" disabled={!customerIdInput.trim()}>
            Look up
          </Button>
        </form>

        {customer.isLoading && <CardSkeleton variant="shimmer" />}
        {customer.isError && <ErrorState description="Could not load customer pattern intelligence." onRetry={() => customer.refetch()} />}
        {customer.data?.status === "NOT_FOUND" && (
          <EmptyState
            icon={BarChart3}
            title="No VERIFIED canonical customer found"
            description={customer.data.reason ?? "This id does not match a resolved canonical customer — patterns are never attached to a pending or unresolved identity."}
          />
        )}
        {customer.data?.status === "OK" && customer.data.patterns.length === 0 && (
          <EmptyState icon={BarChart3} title="No customer patterns available" description="Not enough real data exists yet for this customer." />
        )}
        {customer.data?.status === "OK" && customer.data.patterns.length > 0 && (
          <div className="space-y-4">
            {customer.data.display_name && <p className="text-sm text-muted-foreground">{customer.data.display_name}</p>}
            {customer.data.patterns.map((p, i) => (
              <Reveal key={p.pattern_id} index={i}>
                <PatternCard pattern={p} />
              </Reveal>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
