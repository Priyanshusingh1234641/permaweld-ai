// Global period selector — owner request, 2026-12-04. One shared
// selection (fiscal year + month range via quick picks, or a custom
// range) used by every Tally-data page, remembered across reloads (same
// Zustand `persist` + `partialize` pattern as ui-store.ts). Default:
// current FY (This FY), computed fresh each session from the real
// clock, never a hardcoded fiscal year that would go stale.
import * as React from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { computeQuickPickRange, PeriodRange, PeriodSelection, QuickPick } from "@/lib/period/compute-period";

interface PeriodState {
  quickPick: QuickPick;
  customRange: PeriodRange | null; // only meaningful when quickPick === "custom"
  setQuickPick: (pick: QuickPick) => void;
  setCustomRange: (range: PeriodRange) => void;
  /** Resolves the CURRENT selection into explicit dates, recomputed
   * against today's real date every call — never a stale cached range
   * from whenever the pick was last changed (so "This month"/"This FY"
   * always reflect today, even across a reload days later).
   *
   * Real bug, found live 2026-12-04: calling this AS a Zustand selector
   * (`usePeriodStore((s) => s.getSelection())`) returns a brand-new
   * object every single render, which useSyncExternalStore's default
   * Object.is comparison always sees as "changed" — an infinite render
   * loop ("Maximum update depth exceeded"), confirmed by this store's
   * own tests failing exactly that way once used inside a real
   * component. Call this directly (`usePeriodStore.getState().
   * getSelection()`) only in NON-reactive contexts (event handlers, one-
   * off reads); inside a component, use the usePeriodSelection() hook
   * below instead, which memoizes correctly. */
  getSelection: () => PeriodSelection;
}

export const usePeriodStore = create<PeriodState>()(
  persist(
    (set, get) => ({
      quickPick: "this_fy",
      customRange: null,
      setQuickPick: (pick) => set({ quickPick: pick }),
      setCustomRange: (range) => set({ customRange: range, quickPick: "custom" }),
      getSelection: () => {
        const { quickPick, customRange } = get();
        return computeQuickPickRange(quickPick, new Date(), customRange ?? undefined);
      },
    }),
    {
      name: "permaweld-period-store-v1",
      // Only the user's CHOICE persists — the resolved dates are always
      // recomputed fresh (see getSelection's own comment above).
      partialize: (state) => ({ quickPick: state.quickPick, customRange: state.customRange }),
    }
  )
);

/** The correct way to read the current period selection inside a React
 * component — selects only the two PRIMITIVE/stable-reference fields
 * from the store (safe for useSyncExternalStore's Object.is check), then
 * memoizes the computed PeriodSelection so its object identity only
 * changes when the underlying choice actually does, never on every
 * render. See getSelection's own docstring above for the infinite-loop
 * bug this replaces. */
export function usePeriodSelection(): PeriodSelection {
  const quickPick = usePeriodStore((s) => s.quickPick);
  const customRange = usePeriodStore((s) => s.customRange);
  return React.useMemo(
    () => computeQuickPickRange(quickPick, new Date(), customRange ?? undefined),
    [quickPick, customRange]
  );
}
