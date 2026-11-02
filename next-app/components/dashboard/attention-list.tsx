"use client";
import Link from "next/link";
import { cn } from "@/lib/utils/cn";

// MASTER TASK v2, Part B — "Needs attention today": ONE merged, real list
// (reference: the Tally AI preview mockup's own "Needs attention today"
// card) replacing the dashboard's previous separate Critical AI Insights
// list, Automation Status block, Recent Activity list, Approval Queue
// count, and AI insight strip — every one of those is still reachable in
// full elsewhere (see reference/MASTER_V2_PROGRESS.md's "what moves
// where" table); this is only ever a top-5-by-urgency DIGEST built from
// real, already-fetched data, never a fabricated summary.
export interface AttentionItem {
  id: string;
  severity: "critical" | "high" | "medium" | "low";
  text: string;
  detail?: string;
  actionLabel: string;
  href: string;
}

const SEVERITY_DOT: Record<AttentionItem["severity"], string> = {
  critical: "bg-danger",
  high: "bg-danger",
  medium: "bg-warning",
  low: "bg-muted-foreground",
};

const SEVERITY_RANK: Record<AttentionItem["severity"], number> = { critical: 0, high: 1, medium: 2, low: 3 };

export function sortByUrgency(items: AttentionItem[]): AttentionItem[] {
  return [...items].sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity]);
}

export function AttentionList({ items }: { items: AttentionItem[] }) {
  if (items.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">Nothing needs attention right now.</p>;
  }
  return (
    <ul className="space-y-3">
      {items.slice(0, 5).map((item) => (
        <li key={item.id} className="flex items-start gap-2.5">
          <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", SEVERITY_DOT[item.severity])} aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <p className="text-sm text-foreground">{item.text}</p>
            {item.detail && <p className="mt-0.5 text-xs text-muted-foreground">{item.detail}</p>}
          </div>
          <Link href={item.href} className="shrink-0 text-xs font-semibold text-accent hover:underline">
            {item.actionLabel}
          </Link>
        </li>
      ))}
    </ul>
  );
}
