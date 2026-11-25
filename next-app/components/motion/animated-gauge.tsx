"use client";
import * as React from "react";
import { useReducedMotion } from "motion/react";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// #garc semicircular arc gauge. Exact path/stroke-width/dasharray taken
// from the reference; the fill fraction is computed with the reference's
// own formula (dashoffset = dasharray * (1 - pct/100) — verified against
// its own markup: dasharray="220", and a 69% gauge ships with
// stroke-dashoffset="68", and 220*(1-0.69)=68.2≈68). The reference
// animates by resetting to the EMPTY offset (220) then, on the next two
// animation frames, transitioning to the target offset via a CSS
// `transition`; reproduced here with the same two-rAF pattern so the
// browser has committed the "empty" paint before the transition starts
// (skipping straight to target would render ready-made, un-animated).
const ARC_PATH = "M15 88 A70 70 0 0 1 155 88";
const DASH_ARRAY = 220;
const DURATION_MS = 1600;

export function AnimatedGauge({
  value,
  label,
  trackColor = "var(--border)",
  fillColor = "var(--data-accent)",
  className,
}: {
  /** 0-100. Caller is responsible for clamping/validating — this component never invents a percentage. */
  value: number;
  label?: React.ReactNode;
  trackColor?: string;
  fillColor?: string;
  className?: string;
}) {
  const reduceMotion = useReducedMotion();
  const clamped = Math.min(100, Math.max(0, value));
  const targetOffset = DASH_ARRAY * (1 - clamped / 100);
  const [offset, setOffset] = React.useState(reduceMotion ? targetOffset : DASH_ARRAY);

  // Single targeted eslint-disable (react-hooks/set-state-in-effect) on
  // the first setState call below — there is no pure-render-time
  // alternative: the whole point is forcing the browser to COMMIT a paint
  // at the "empty" offset before a later frame flips to the target, so
  // the CSS `transition` on stroke-dashoffset has two genuinely different
  // painted values to animate between (jumping straight to the target
  // offset on a value change would skip the transition entirely, since a
  // CSS transition needs an actual prior committed paint to animate
  // from). Matches this codebase's own established pattern for this
  // exact lint rule — see hooks/use-voice-conversation.ts's identical
  // comment; the linter only ever flags the first setState call in an
  // effect, confirmed again here.
  React.useEffect(() => {
    if (reduceMotion) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setOffset(targetOffset);
      return;
    }
    setOffset(DASH_ARRAY);
    const raf1 = requestAnimationFrame(() => {
      const raf2 = requestAnimationFrame(() => setOffset(targetOffset));
      return () => cancelAnimationFrame(raf2);
    });
    return () => cancelAnimationFrame(raf1);
  }, [targetOffset, reduceMotion]);

  return (
    <div className={className} style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
      <svg viewBox="0 0 170 96" width={170} style={{ maxWidth: "100%", height: "auto" }}>
        <path d={ARC_PATH} stroke={trackColor} strokeWidth={16} fill="none" strokeLinecap="round" />
        <path
          d={ARC_PATH}
          stroke={fillColor}
          strokeWidth={16}
          fill="none"
          strokeLinecap="round"
          strokeDasharray={DASH_ARRAY}
          strokeDashoffset={offset}
          style={{ transition: reduceMotion ? "none" : `stroke-dashoffset ${DURATION_MS}ms var(--ease-spring)` }}
        />
      </svg>
      {label && <div style={{ marginTop: -44 }}>{label}</div>}
    </div>
  );
}
