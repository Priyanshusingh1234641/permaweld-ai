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
    // Visual acceptance audit — the reference's own revealed source code
    // (shown as on-screen b-roll throughout the supplied video) defines
    // its StatsCard as `motion.div whileHover={{ y: -5 }}`, the direct
    // equivalent of this component. Reproduced here as a pure-CSS
    // transform/shadow transition (no framer-motion dependency added —
    // same "CSS only, GPU-friendly transform/opacity" approach the AI
    // orb's own animations already established) and scoped to this one
    // stat-card component, not the generic shared `Card` used for
    // arbitrary content elsewhere in the app. Three details confirmed
    // live via computed-style inspection, not assumed: (1) Tailwind v4
    // animates translate utilities through the CSS `translate`
    // property, not `transform` — transitioning `transform` alone left
    // the lift snapping instantly; (2) `.shadow-popover` is a plain CSS
    // class (globals.css), not a registered Tailwind utility, so a bare
    // `hover:shadow-popover` was silently a no-op everywhere in the app
    // that used it (7 files, several pre-dating this component); (3)
    // even switched to the arbitrary-value form, the hover shadow still
    // didn't apply, because globals.css's `.shadow-card`/`.shadow-popover`
    // classes are UNLAYERED CSS while Tailwind's utilities live inside
    // `@layer utilities` — unlayered CSS always wins the cascade
    // regardless of specificity or source order, so only an explicit
    // `!important` (Tailwind's trailing `!`) actually overrides it.
    <Card className="transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-1 hover:shadow-[var(--shadow-popover)]!">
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
