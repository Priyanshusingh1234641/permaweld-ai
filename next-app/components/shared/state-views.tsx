import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils/cn";

// Part 15/16/26 — every major section gets Loading/Empty/Error/Success
// states; errors never show a raw stack trace, and an unavailable data
// point says so explicitly rather than being silently omitted or faked.

export function SectionSkeleton({
  rows = 3,
  className,
  variant = "pulse",
}: {
  rows?: number;
  className?: string;
  variant?: "pulse" | "shimmer";
}) {
  return (
    <div className={cn("space-y-2", className)}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} variant={variant} className="h-10 w-full" />
      ))}
    </div>
  );
}

// Dashboard 3D/motion redesign — variant="shimmer" opt-in (GET /api/overview
// is slow; the dashboard's own skeleton state needed to "look good while
// loading" per the task's own instruction). Default stays "pulse" —
// every pre-existing CardSkeleton call site across the app is unaffected.
export function CardSkeleton({ className, variant = "pulse" }: { className?: string; variant?: "pulse" | "shimmer" }) {
  return (
    <div className={cn("space-y-3 rounded-[var(--radius-card)] border border-border bg-surface p-5", className)}>
      <Skeleton variant={variant} className="h-3 w-24" />
      <Skeleton variant={variant} className="h-7 w-32" />
      <Skeleton variant={variant} className="h-3 w-20" />
    </div>
  );
}

export function EmptyState({
  title,
  description,
  icon: Icon = Inbox,
}: {
  title: string;
  description?: string;
  icon?: React.ComponentType<{ className?: string }>;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-[var(--radius-card)] border border-dashed border-border bg-surface-muted/50 px-6 py-12 text-center">
      <Icon className="mb-1 size-6 text-muted-foreground" />
      <p className="text-sm font-medium text-foreground">{title}</p>
      {description && <p className="max-w-sm text-xs text-muted-foreground">{description}</p>}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  description,
  onRetry,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-[var(--radius-card)] border border-danger/20 bg-danger-soft/40 px-6 py-10 text-center">
      <AlertTriangle className="size-6 text-danger" />
      <div>
        <p className="text-sm font-medium text-foreground">{title}</p>
        {description && <p className="mt-1 max-w-sm text-xs text-muted-foreground">{description}</p>}
      </div>
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry}>
          <RefreshCw className="size-3.5" />
          Retry
        </Button>
      )}
    </div>
  );
}

// Phase 17 — UX consistency fix. This was "Data not available" (lowercase
// "not"), the only place in the app using that casing — every other
// manually-written instance (metric-comparison-tile.tsx,
// customer-intelligence-table.tsx, quotation-intelligence-tab.tsx,
// product-stock-table.tsx, historical-intelligence/page.tsx) already used
// "Data Not Available." Standardized on the majority convention; no
// wording or meaning changed, text-casing only.
export function DataNotAvailable({ label }: { label?: string }) {
  return <span className="text-sm italic text-muted-foreground">{label ?? "Data Not Available"}</span>;
}

export function NotImplemented({ feature }: { feature: string }) {
  return (
    <EmptyState
      title="Coming soon"
      description={`${feature} is not implemented yet — the backend has no API for it today, so this page does not show fabricated data.`}
    />
  );
}
