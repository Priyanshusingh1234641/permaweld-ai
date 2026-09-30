import type { LucideIcon } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { DataNotAvailable } from "@/components/shared/state-views";
import { cn } from "@/lib/utils/cn";

export function MetricCard({
  label,
  value,
  icon: Icon,
  tone = "neutral",
  hint,
  delta,
  deltaDirection,
}: {
  label: string;
  value: string | number | null | undefined;
  icon?: LucideIcon;
  tone?: "neutral" | "success" | "warning" | "danger";
  hint?: string;
  /** Legacy MetricCard's "delta" — a short comparison string, e.g. "+12% vs 2024-25". */
  delta?: string;
  deltaDirection?: "up" | "down";
}) {
  const toneClass = {
    neutral: "text-foreground",
    success: "text-success",
    warning: "text-warning",
    danger: "text-danger",
  }[tone];

  return (
    <Card>
      <CardContent className="p-5">
        <div className="flex items-start justify-between">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
          {Icon && <Icon className="size-4 text-muted-foreground" />}
        </div>
        <p className={cn("font-display tabular-nums mt-2 text-2xl font-semibold", toneClass)}>
          {value === null || value === undefined ? <DataNotAvailable /> : value}
        </p>
        {delta && (
          <p className={cn("mt-1 text-xs font-medium", deltaDirection === "down" ? "text-danger" : "text-success")}>{delta}</p>
        )}
        {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  );
}
