import { cn } from "@/lib/utils/cn";

// Dashboard 3D/motion redesign — "shimmer" is a new opt-in variant (a
// translateX gradient sweep, app/globals.css's .skeleton-shimmer —
// transform-only, never animated background-position). Default stays
// "pulse" (Tailwind's own animate-pulse, unchanged) so every existing
// caller across the app keeps its exact current look; only the new
// dashboard skeletons opt into "shimmer" explicitly.
export function Skeleton({
  className,
  variant = "pulse",
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { variant?: "pulse" | "shimmer" }) {
  return (
    <div
      className={cn(
        "rounded-[var(--radius-control)] bg-surface-muted",
        variant === "pulse" ? "animate-pulse" : "skeleton-shimmer",
        className
      )}
      {...props}
    />
  );
}
