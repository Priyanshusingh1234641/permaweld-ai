"use client";
import * as React from "react";
import { checkDuplicate } from "@/lib/api/data-entry";
import type { DuplicateCheckResult } from "@/types/data-entry";

// Port of web/src/pages/DataEntry.tsx's useDuplicateCheck — debounced
// (400ms, matching the legacy value) live duplicate warning before a
// desk saves a new sales/billing/tender entry. Never blocks saving on its
// own — it's an advisory warning the legacy app also only ever warns with.
// "quotation" was added in Smart Features Phase 5, "outstanding" in
// MASTER TASK v3 Part 7 — both reuse this exact same hook/endpoint shape
// rather than a new duplicate-detection mechanism.
export function useDuplicateCheck(
  kind: "sales" | "billing" | "tender" | "quotation" | "outstanding",
  params: Record<string, string>,
  enabled: boolean
): DuplicateCheckResult | null {
  const [result, setResult] = React.useState<DuplicateCheckResult | null>(null);
  const paramsKey = JSON.stringify(params);

  React.useEffect(() => {
    if (!enabled) return;
    const handle = setTimeout(() => {
      checkDuplicate(kind, params)
        .then(setResult)
        .catch(() => setResult(null));
    }, 400);
    return () => clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, enabled, paramsKey]);

  // Derived, not stored — avoids a synchronous setState-in-effect just to
  // clear stale state when the caller disables the check.
  return enabled ? result : null;
}
