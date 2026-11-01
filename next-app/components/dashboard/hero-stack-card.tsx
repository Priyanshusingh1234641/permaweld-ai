"use client";
import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { Tilt3D } from "@/components/motion/tilt-3d";
import { EmptyState } from "@/components/shared/state-views";

// Master task Part 2 — the SAME genuine 3D tilt-card mechanism
// components/dashboard/tender-stack-card.tsx already established
// (reusing Tilt3D unchanged, same 3-layer .tilt-stack markup), factored
// out here so each of the 4 desk home pages' own "hero stack" renders
// through ONE shared component instead of 4 near-identical copies of the
// same animation code. Every field below is real, caller-supplied data —
// this component invents nothing; `badge`/`meta`/`moreCount` are all
// optional so a caller never has to fabricate a value it doesn't have.
export function HeroStackCard({
  eyebrow,
  title,
  subtitle,
  value,
  badge,
  moreLabel,
  href,
  hrefLabel,
  emptyTitle,
  emptyDescription,
}: {
  eyebrow: string;
  title: string | null;
  subtitle?: string | null;
  value?: ReactNode;
  badge?: ReactNode;
  moreLabel?: string | null;
  href: string;
  hrefLabel: string;
  emptyTitle: string;
  emptyDescription: string;
}) {
  if (!title) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="min-w-0 flex-1 basis-[200px]">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{eyebrow}</p>
        <p className="mt-2 truncate font-display text-lg font-semibold text-foreground">{title}</p>
        {subtitle && <p className="mt-0.5 text-sm text-muted-foreground">{subtitle}</p>}
        {value !== undefined && <p className="mt-3 font-display text-2xl font-semibold tabular-nums text-foreground">{value}</p>}
        {(badge || moreLabel) && (
          <div className="mt-2 flex items-center gap-2">
            {badge}
            {moreLabel && <span className="text-xs text-muted-foreground">{moreLabel}</span>}
          </div>
        )}
        <Link href={href} className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
          {hrefLabel} <ArrowUpRight className="size-3" />
        </Link>
      </div>

      <Tilt3D className="h-[190px] flex-1 basis-[220px]" aria-label="3D card, move pointer to tilt">
        <div className="tilt-stack">
          <div className="tilt-layer" style={{ "--z": -2, width: 210, height: 132, left: -105, top: -66, borderRadius: 15 } as React.CSSProperties}>
            <div
              className="size-full rounded-[inherit]"
              style={{ background: "linear-gradient(135deg,#6e8e73,#3d5a43)", boxShadow: "0 34px 34px -8px rgba(30,50,30,.45)" }}
            />
          </div>
          <div className="tilt-layer" style={{ "--z": -1, width: 210, height: 132, left: -105, top: -66, borderRadius: 15 } as React.CSSProperties}>
            <div className="size-full rounded-[inherit]" style={{ background: "linear-gradient(135deg,#adc4af,#7f9e83)" }} />
          </div>
          <div
            className="tilt-layer overflow-hidden"
            style={{ "--z": 0, width: 210, height: 132, left: -105, top: -66, borderRadius: 15 } as React.CSSProperties}
          >
            <div
              className="relative size-full rounded-[inherit] p-4"
              style={{
                background: "linear-gradient(125deg,#fefefc 0%,#eceee8 45%,#d6dbd3 100%)",
                boxShadow: "inset 0 1px 0 #fff, 0 2px 0 #c6cbc3",
              }}
            >
              <span className="tilt-shine" />
              <span className="absolute right-3.5 top-3 text-[10.5px] font-extrabold tracking-wide text-[color:var(--data-accent)]">
                PERMAWELD
              </span>
              <span className="absolute bottom-4 left-4 max-w-[75%] truncate text-xs font-semibold text-[#59605a]">{title}</span>
            </div>
          </div>
        </div>
      </Tilt3D>
    </div>
  );
}
