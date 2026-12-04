"use client";
import * as React from "react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { usePeriodStore } from "@/stores/period-store";
import { QUICK_PICK_LABELS, QuickPick } from "@/lib/period/compute-period";

// Added 2026-12-04 (global period selector) — one shared control for
// every Tally-data page. Reads/writes the shared Zustand period store
// (persisted — "remember the choice"), never its own local state, so
// every page using this component always reflects the SAME selection.
export function PeriodSelector({ className }: { className?: string }) {
  const quickPick = usePeriodStore((s) => s.quickPick);
  const customRange = usePeriodStore((s) => s.customRange);
  const setQuickPick = usePeriodStore((s) => s.setQuickPick);
  const setCustomRange = usePeriodStore((s) => s.setCustomRange);

  const [draftFrom, setDraftFrom] = React.useState(customRange?.from ?? "");
  const [draftTo, setDraftTo] = React.useState(customRange?.to ?? "");

  function handlePickChange(value: string) {
    const pick = value as QuickPick;
    if (pick === "custom") {
      // Don't commit a custom range until both dates are actually
      // filled in — switching the dropdown to "Custom" alone must never
      // silently apply an incomplete/stale range.
      if (draftFrom && draftTo) setCustomRange({ from: draftFrom, to: draftTo });
      else setQuickPick("custom");
    } else {
      setQuickPick(pick);
    }
  }

  function commitCustomRange(nextFrom: string, nextTo: string) {
    if (nextFrom && nextTo) setCustomRange({ from: nextFrom, to: nextTo });
  }

  return (
    <div className={className ?? "flex flex-wrap items-center gap-2"}>
      <Select value={quickPick} onValueChange={handlePickChange}>
        <SelectTrigger className="w-36">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {(Object.keys(QUICK_PICK_LABELS) as QuickPick[]).map((pick) => (
            <SelectItem key={pick} value={pick}>
              {QUICK_PICK_LABELS[pick]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {quickPick === "custom" && (
        <div className="flex items-center gap-2">
          <Input
            type="date"
            value={draftFrom}
            onChange={(e) => {
              setDraftFrom(e.target.value);
              commitCustomRange(e.target.value, draftTo);
            }}
            className="w-36"
            aria-label="Custom period start date"
          />
          <span className="text-xs text-muted-foreground">to</span>
          <Input
            type="date"
            value={draftTo}
            onChange={(e) => {
              setDraftTo(e.target.value);
              commitCustomRange(draftFrom, e.target.value);
            }}
            className="w-36"
            aria-label="Custom period end date"
          />
        </div>
      )}
    </div>
  );
}
