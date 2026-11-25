"use client";
import * as React from "react";
import { animate, useReducedMotion } from "motion/react";
import { formatNumber } from "@/lib/utils/format";
import { DataNotAvailable } from "@/components/shared/state-views";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// [data-count] count-up (250ms start delay, 1400ms duration, ease-out-cubic
// e = 1-(1-p)^3, en-IN grouped digits via toLocaleString('en-IN')). Reused
// here via motion/react's imperative animate() with that EXACT easing
// function (not an approximated preset), driving a plain number through
// state — never re-implementing formatting: callers pass one of the
// existing lib/utils/format.ts formatters (formatNumber by default,
// formatCompactInr for lakh/crore-aware currency tiles, matching the
// user's explicit "en-IN format, ₹, lakh/crore aware" requirement) so a
// mid-count-up frame renders through the exact same formatter as the
// final value — never a differently-rounded intermediate shape.
const EASE_OUT_CUBIC = (p: number) => 1 - Math.pow(1 - p, 3);
const DURATION_S = 1.4; // --dur-count-up
const DELAY_S = 0.25; // --delay-count-up

export function CountUp({
  value,
  format = formatNumber,
  className,
}: {
  value: number | null | undefined;
  format?: (n: number) => string;
  className?: string;
}) {
  const reduceMotion = useReducedMotion();
  const [display, setDisplay] = React.useState(0);
  const hasValue = typeof value === "number" && !Number.isNaN(value);

  // reduceMotion renders `value` directly below (no state involved, so
  // there is nothing to set from the effect for that case). The effect
  // below only ever calls setDisplay from inside animate()'s own
  // onUpdate callback — never a direct synchronous call in the effect
  // body — motion's animate() starts its first tick at 0 essentially
  // immediately, so no separate "reset to 0" call is needed either.
  React.useEffect(() => {
    if (!hasValue || reduceMotion) return;
    const controls = animate(0, value, {
      duration: DURATION_S,
      delay: DELAY_S,
      ease: EASE_OUT_CUBIC,
      onUpdate: (v) => setDisplay(v),
    });
    return () => controls.stop();
  }, [value, hasValue, reduceMotion]);

  // Same DataNotAvailable fallback MetricCard itself already uses for a
  // null/undefined value — never animate toward a fabricated 0.
  if (!hasValue) return <DataNotAvailable />;
  if (reduceMotion) return <span className={className}>{format(value)}</span>;
  return <span className={className}>{format(display)}</span>;
}
