"use client";
import * as React from "react";
import { useReducedMotion } from "motion/react";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// .draw / @keyframes draw (stroke-dasharray/stroke-dashoffset path reveal,
// 1.6s ease, 0.4s delay). A plain SVG <path> wrapper for any line/sparkline
// that wants the reference's draw-in — e.g. the "New customers" sparkline
// shape. Uses pathLength=1 (a standard SVG trick) instead of guessing a
// pixel dash length per path, so this works for any path's actual drawn
// length without per-chart tuning.
export function DrawPath({ reducedMotionFallback = true, ...props }: React.SVGProps<SVGPathElement> & { reducedMotionFallback?: boolean }) {
  const reduceMotion = useReducedMotion();
  if (reduceMotion && reducedMotionFallback) {
    return <path {...props} />;
  }
  return (
    <path
      {...props}
      pathLength={1}
      strokeDasharray={1}
      style={{
        strokeDashoffset: 1,
        animation: "path-draw var(--dur-draw) var(--delay-draw) ease forwards",
        ...props.style,
      }}
    />
  );
}
