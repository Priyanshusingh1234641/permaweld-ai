"use client";
import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { Tilt3D } from "@/components/motion/tilt-3d";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatCompactInr } from "@/lib/utils/format";
import { fullNameTitleCase } from "@/components/dashboard/desk-page-header";
import type { TenderRecord } from "@/types/tender";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// .scene/.stack/.cc 3-layer bank-card stack, genuine perspective 3D tilt.
// Reused here for real Pending tenders instead of a bank card. No
// "deadline"/"due date" field exists anywhere in the real tender data
// model (fastapi_service/routers/tender.py, types/tender.ts) — per
// explicit instruction, this never claims one; the front card shows the
// highest-value real Pending tender (client, service_type, value, status)
// only, and the two layers behind it are purely decorative depth (no
// third/fourth tender's data is readable on them, same as the reference's
// own back two card layers, which show no data either — just colour).
export function TenderStackCard({ tenders }: { tenders: TenderRecord[] }) {
  const pending = tenders.filter((t) => t.status === "Pending").sort((a, b) => b.tender_value - a.tender_value);
  const top = pending[0];

  if (!top) {
    return (
      <EmptyState title="No pending tenders" description="All tenders are either awarded or closed — nothing is currently Pending." />
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-4">
      <div className="min-w-0 flex-1 basis-[200px]">
        {/* Live-review fix — forced ALL CAPS removed (same pattern as
            hero-stack-card.tsx's own eyebrow); client name title-cased
            instead of the raw Tally record casing, wraps to 2 lines
            instead of overflowing. */}
        <p className="text-xs font-medium tracking-wide text-muted-foreground">Highest-value pending tender</p>
        <p className="mt-2 line-clamp-2 font-display text-lg font-semibold text-foreground">{fullNameTitleCase(top.client_name)}</p>
        <p className="mt-0.5 text-sm text-muted-foreground">{top.service_type || top.category || "Tender"}</p>
        <p className="mt-3 font-display text-2xl font-semibold tabular-nums text-foreground">{formatCompactInr(top.tender_value)}</p>
        <div className="mt-2 flex items-center gap-2">
          <Badge variant="warning">{top.status}</Badge>
          {pending.length > 1 && <span className="text-xs text-muted-foreground">+{pending.length - 1} more pending</span>}
        </div>
        <Link href="/tender" className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
          Open Tender pipeline <ArrowUpRight className="size-3" />
        </Link>
      </div>

      <Tilt3D className="h-[150px] flex-1 basis-[200px]" aria-label="3D tender card, move pointer to tilt">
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
                  Live-review fix — same reasoning as hero-stack-card.tsx's
                  identical badge: this decorative card is not the primary
                  readable copy (the text column to the left shows the
                  full title-cased name); line-clamp-2 at a smaller size
                  wraps on word boundaries instead of cutting mid-word. */}
              <span className="absolute bottom-3.5 left-3.5 line-clamp-2 max-w-[75%] text-xs font-semibold leading-tight text-[#454b46]">
                {fullNameTitleCase(top.client_name)}
              </span>
            </div>
          </div>
        </div>
      </Tilt3D>
    </div>
  );
}
