"use client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { PatternRecord } from "@/types/pattern-intelligence";

const STATUS_VARIANT: Record<string, "info" | "neutral"> = {
  OBSERVED_CHANGE: "info",
  INSUFFICIENT_DATA: "neutral",
  NO_DATA: "neutral",
  UNAVAILABLE: "neutral",
};

// Deliberately renders ONLY summary/metrics/provenance text the backend
// already computed — no score, no color-coded risk/health scale (Phase 32
// forbids churn/risk/propensity/health-score vocabulary entirely).
export function PatternCard({ pattern }: { pattern: PatternRecord }) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between space-y-0">
        <div>
          <CardTitle className="text-base">{pattern.pattern_type.replaceAll("_", " ")}</CardTitle>
          <p className="mt-1 text-xs text-muted-foreground">
            {pattern.evidence_count} record(s) · {pattern.source_categories.join(", ") || "no source"}
          </p>
        </div>
        <Badge variant={STATUS_VARIANT[pattern.status] ?? "neutral"}>{pattern.status.replaceAll("_", " ")}</Badge>
      </CardHeader>
      <CardContent className="space-y-2">
        <p className="text-sm">{pattern.summary}</p>
        <p className="text-xs text-muted-foreground">
          Data quality: {pattern.data_quality_status}
          {pattern.identity_status && <> · Identity: {pattern.identity_status}</>}
          {" · "}Generated {new Date(pattern.generated_at).toLocaleString()}
        </p>
      </CardContent>
    </Card>
  );
}
