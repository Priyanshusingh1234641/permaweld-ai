import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Card, CardContent, type CardHoverVariant } from "@/components/ui/card";
import { DataNotAvailable } from "@/components/shared/state-views";
import { CountUp } from "@/components/motion/count-up";
import { formatNumber } from "@/lib/utils/format";
import { cn } from "@/lib/utils/cn";

export function MetricCard({
  label,
  value,
  icon: Icon,
  tone = "neutral",
  hint,
  delta,
  deltaDirection,
  numericValue,
  formatValue = formatNumber,
  hoverLift,
  highlight = false,
  className,
  chart,
  /** Live-review fix — custom text for the `value === null` fallback
   * (default "Data Not Available"), e.g. "Not set" for a real field that
   * genuinely has no configured value (an OD limit of 0 meaning "never
   * entered," not "zero") — distinct from the generic "couldn't load
   * this" meaning the default wording carries. */
  unavailableLabel,
}: {
  label: string;
  value: string | number | null | undefined;
  icon?: LucideIcon;
  /** MASTER TASK v2, Part B — a small real mini-chart (MiniSparkline/
   * MiniTrendLine/MiniRing), rendered in the same top-right slot `icon`
   * normally occupies, instead of it. Never both at once — a KPI tile
   * either has an icon or a chart, matching the reference's own tiles. */
  chart?: ReactNode;
  tone?: "neutral" | "success" | "warning" | "danger";
  hint?: string;
  /** Legacy MetricCard's "delta" — a short comparison string, e.g. "+12% vs 2024-25". */
  delta?: string;
  deltaDirection?: "up" | "down";
  /** Dashboard 3D/motion redesign — when provided, the displayed number
   * animates via CountUp (reference: [data-count], ease-out-cubic,
   * 1.4s) instead of rendering `value` as static text. `value` is still
   * required (used for the loading/DataNotAvailable fallback shape and
   * as the display for every pre-existing caller that omits this). */
  numericValue?: number | null;
  /** Formatter CountUp uses per-frame — formatNumber by default,
   * formatCompactInr for lakh/crore-aware currency tiles. */
  formatValue?: (n: number) => string;
  hoverLift?: CardHoverVariant;
  unavailableLabel?: string;
  /** Dashboard 3D/motion redesign — the reference's one sage "Activity ·
   * Live" tile among otherwise-white cards (reference: .card.act). Used
   * for exactly one KPI (Total Revenue) on the redesigned dashboard. */
  highlight?: boolean;
  className?: string;
}) {
  const toneClass = {
    neutral: "text-foreground",
    success: "text-success",
    warning: "text-warning",
    danger: "text-danger",
  }[tone];

  return (
    // UI-match pass's hand-rolled hover transition (translate/shadow) is
    // now the Card primitive's own default (hoverLift="lift", reference-
    // matched tokens — app/globals.css's .card-hover-lift) — dropped here
    // to avoid two competing hover transitions stacking on the same
    // element; `hoverLift` still passes through for a caller that needs
    // the "shadow" opt-out (none currently do for MetricCard, but kept
    // for parity with Card's own API).
    <Card
      hoverLift={hoverLift}
      className={cn(
        // Visual review pass — a KPI tile is only ever used as one cell in
        // a CSS grid row of several (often with different hint/delta
        // content, so different natural heights); without h-full each
        // card only grows to its own content instead of the grid row's
        // full height, misaligning the row's bottom edges even though the
        // grid cells themselves are already equal height.
        "h-full",
        highlight &&
          "border-transparent bg-[linear-gradient(140deg,color-mix(in_srgb,var(--data-accent)_70%,white),var(--data-accent))]",
        className
      )}
    >
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-2">
          {/* MASTER TASK v2, Part A.4 — the reference's KPI labels are
              sentence case (reference: .lab, no text-transform), not ALL
              CAPS. */}
          <p className={cn("text-xs font-medium", highlight ? "text-white/75" : "text-muted-foreground")}>{label}</p>
          {chart ? (
            <div className={highlight ? "text-white/80" : "text-[var(--data-accent)]"}>{chart}</div>
          ) : (
            Icon && <Icon className={cn("size-4", highlight ? "text-white/75" : "text-muted-foreground")} />
          )}
        </div>
        <p className={cn("font-display tabular-nums mt-2 text-2xl font-semibold", highlight ? "text-white" : toneClass)}>
          {value === null || value === undefined ? (
            <DataNotAvailable label={unavailableLabel} />
          ) : typeof numericValue === "number" ? (
            <CountUp value={numericValue} format={formatValue} />
          ) : (
            value
          )}
        </p>
        {delta && (
          <p className={cn("mt-1 text-xs font-medium", deltaDirection === "down" ? "text-danger" : "text-success")}>{delta}</p>
        )}
        {hint && <p className={cn("mt-1 text-xs", highlight ? "text-white/70" : "text-muted-foreground")}>{hint}</p>}
      </CardContent>
    </Card>
  );
}
