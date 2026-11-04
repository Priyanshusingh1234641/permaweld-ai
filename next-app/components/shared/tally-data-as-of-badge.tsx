import { formatLongDate } from "@/lib/utils/format";

// MASTER TASK v3 — data-as-of labelling. The owner's Tally source on
// this laptop is a scheduled backup copy whose real last voucher is
// 2025-07-23 (live office Tally comes later) — every page showing
// Tally-sourced figures must say so, derived from the real data (never
// hardcoded), so this stays correct on its own once a fresher source is
// connected. One shared component so the wording is identical
// everywhere it appears (dashboard, desk pages, /data-accuracy).
export function TallyDataAsOfBadge({ asOf, className }: { asOf: string | null | undefined; className?: string }) {
  if (!asOf) {
    return (
      <span className={className ?? "text-xs text-muted-foreground"}>
        Tally data: no voucher data available.
      </span>
    );
  }
  return (
    <span className={className ?? "text-xs text-muted-foreground"}>
      Tally data up to {formatLongDate(asOf)}.
    </span>
  );
}
