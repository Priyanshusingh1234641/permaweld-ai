import type { ReactNode } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils/cn";

// One large, prominent figure at the top of each financial page — "clear
// financial hierarchy" per the design brief, distinct from the smaller
// MetricCard grid used for secondary figures on the same page.
export function HeadlineMetric({
  label,
  value,
  tone = "neutral",
  caption,
  badge,
}: {
  label: string;
  value: string;
  tone?: "neutral" | "success" | "warning" | "danger";
  caption?: string;
  /** Optional status badge (e.g. Provisional/Accountant Confirmed on
   * /pnl) rendered next to the label. Omitted by default — every other
   * caller of this shared card is unaffected. */
  badge?: ReactNode;
}) {
  const toneClass = {
    neutral: "text-foreground",
    success: "text-success",
    warning: "text-warning",
    danger: "text-danger",
  }[tone];

  return (
    <Card>
      <CardContent className="p-6">
        {/* Live-review fix — forced ALL CAPS via `uppercase` regardless
            of the caller's own label casing (the actual cause of "TOTAL
            OUTSTANDING" on /outstanding); every caller already passes
            real sentence-case text. */}
        <div className="flex items-center gap-2">
          <p className="text-xs font-medium tracking-wide text-muted-foreground">{label}</p>
          {badge}
        </div>
        <p className={cn("font-display tabular-nums mt-2 text-4xl font-bold", toneClass)}>{value}</p>
        {caption && <p className="mt-2 text-xs text-muted-foreground">{caption}</p>}
      </CardContent>
    </Card>
  );
}
