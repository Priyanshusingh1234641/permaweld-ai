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
    // Visual review pass — "keep key info left": the real text column
    // stays first in source order and first visually at every width that
    // matters (it only drops below the 3D card on the narrowest wraps,
    // same as before — no change to that). Gap/height trimmed from the
    // original to reduce empty space around a card whose own content is
    // usually short (a name + one figure).
    <div className="flex flex-wrap items-center gap-4">
      <div className="min-w-0 flex-1 basis-[200px]">
        {/* Live-review fix — was forced ALL CAPS via `uppercase` on this
            shared component (used by every desk page's hero card, not
            just /tender) regardless of what case the caller's own
            `eyebrow` string used; every caller already passes real
            sentence-case text (see each desk page), so this only ever
            fought that, never added real information. */}
        <p className="text-xs font-medium tracking-wide text-muted-foreground">{eyebrow}</p>
        {/* Live-review fix — `truncate` cut long real customer/product
            names off mid-word with no way to read the rest (this is the
            ONE place on the page that shows the full name — the 3D
            card's own copy below is explicitly a shorter decorative
            echo). Wraps to 2 lines instead; a name that still overflows
            that gets an ellipsis at a word boundary (line-clamp), never
            mid-word. */}
        <p className="mt-2 line-clamp-2 font-display text-lg font-semibold text-foreground">{title}</p>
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

      <Tilt3D className="h-[150px] flex-1 basis-[200px]" aria-label="3D card, move pointer to tilt">
        <div className="tilt-stack">
          <div className="tilt-layer" style={{ "--z": -2, width: 190, height: 118, left: -95, top: -59, borderRadius: 15 } as React.CSSProperties}>
            <div
              className="size-full rounded-[inherit]"
              style={{ background: "linear-gradient(135deg,#6e8e73,#3d5a43)", boxShadow: "0 34px 34px -8px rgba(30,50,30,.45)" }}
            />
          </div>
          <div className="tilt-layer" style={{ "--z": -1, width: 190, height: 118, left: -95, top: -59, borderRadius: 15 } as React.CSSProperties}>
            <div className="size-full rounded-[inherit]" style={{ background: "linear-gradient(135deg,#adc4af,#7f9e83)" }} />
          </div>
          <div
            className="tilt-layer overflow-hidden"
            style={{ "--z": 0, width: 190, height: 118, left: -95, top: -59, borderRadius: 15 } as React.CSSProperties}
          >
            <div
              className="relative size-full rounded-[inherit] p-3.5"
              style={{
                background: "linear-gradient(125deg,#fefefc 0%,#eceee8 45%,#d6dbd3 100%)",
                boxShadow: "inset 0 1px 0 #fff, 0 2px 0 #c6cbc3",
              }}
            >
              <span className="tilt-shine" />
              <span className="absolute right-3 top-2.5 text-[10.5px] font-extrabold tracking-wide text-[color:var(--data-accent)]">
                PERMAWELD
              </span>
              {/* Visual review pass — was text-xs under a 52deg/-32deg
                  skew (barely legible); now text-sm under the shallower
                  30deg/-16deg rest skew (app/globals.css's .tilt-layer).
                  Live-review fix — this small decorative card is not the
                  primary readable copy of the name (the text column to
                  the left shows the full name, unclipped); `truncate`
                  here cut even short real names mid-word at this card's
                  ~142px width. line-clamp-2 at a smaller size wraps on
                  word boundaries instead — a name that still overflows
                  2 lines gets an ellipsis at a word boundary, never
                  mid-word. */}
              <span className="absolute bottom-3.5 left-3.5 line-clamp-2 max-w-[75%] text-xs font-semibold leading-tight text-[#454b46]">{title}</span>
            </div>
          </div>
        </div>
      </Tilt3D>
    </div>
  );
}
