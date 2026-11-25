"use client";
import * as React from "react";
import { motion, useReducedMotion } from "motion/react";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// .card / @keyframes rise (translateY 22px->0, scale .98->1, 700ms,
// cubic-bezier(.2,.8,.2,1)) staggered by the --d custom property * 70ms.
// Reveal is the React/motion-react equivalent of one .card's own rise-in;
// Stagger assigns each child's index automatically so callers never hand-
// compute a delay. useReducedMotion() (motion/react's own OS-level hook)
// renders the final, settled state immediately — never stuck at opacity 0,
// per the explicit requirement.
const EASE = [0.2, 0.8, 0.2, 1] as const;
const STAGGER_STEP_S = 0.07; // 70ms, matches --stagger-step in globals.css

export function Reveal({
  index = 0,
  children,
  className,
}: {
  index?: number;
  children: React.ReactNode;
  className?: string;
}) {
  const reduceMotion = useReducedMotion();

  if (reduceMotion) {
    return <div className={className}>{children}</div>;
  }

  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 22, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.7, delay: index * STAGGER_STEP_S, ease: EASE }}
    >
      {children}
    </motion.div>
  );
}

// Wraps each direct child element in its own Reveal, index assigned by
// position — convenient for a simple vertical list of rows. Non-element
// children (strings, null) pass through untouched.
//
// NOT for a CSS Grid of cards: Reveal's wrapper div becomes the actual
// grid item, so a child's own `col-span-*`/`row-span-*` class would stop
// taking effect once wrapped. For a KPI/bento grid, call <Reveal index={i}>
// directly inside your own .map() instead, with the span classes on the
// child you pass in — see app/(dashboard)/dashboard/page.tsx.
export function Stagger({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={className}>
      {React.Children.map(children, (child, i) => (React.isValidElement(child) ? <Reveal index={i}>{child}</Reveal> : child))}
    </div>
  );
}
