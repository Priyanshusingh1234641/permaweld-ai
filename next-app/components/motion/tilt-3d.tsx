"use client";
import * as React from "react";
import { useReducedMotion } from "motion/react";
import { cn } from "@/lib/utils/cn";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// .scene/.stack/.cc (genuine perspective 3D: rotateX/rotateZ/translateZ,
// transform-style:preserve-3d — confirmed present in the HTML reference,
// unlike the reference VIDEO which has no card tilt at all; per this
// task's own instruction the HTML wins where they differ). Pointer-driven,
// rAF-free (the reference itself drives this via a plain pointermove
// listener writing CSS custom properties — already as cheap as rAF-
// batching would be, since the browser coalesces pointermove/style writes
// to one paint per frame on its own), transform-only, off on touch
// (gated by a (hover:hover) and (pointer:fine) media query, matching the
// reference's own touch-action:pan-y intent of never fighting a touch
// scroll) and off entirely under prefers-reduced-motion (tilt tracking
// never engages; children render at the flat, untilted rest transform the
// consuming layer's own CSS defines).
//
// This component only supplies the POINTER-TRACKING MECHANISM (the
// .scene equivalent) — it exposes --rx/--rz/--sx/--spread as CSS custom
// properties on its own element for children to consume exactly like the
// reference's own .cc rule does, so a caller's layered-card markup stays
// plain CSS (see components/dashboard/tender-stack-card.tsx), not a prop
// API this component would have to guess the right shape for.
const FINE_POINTER_QUERY = "(hover: hover) and (pointer: fine)";

export function Tilt3D({ children, className }: { children: React.ReactNode; className?: string }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const reduceMotion = useReducedMotion();
  // Lazy initializer (not an effect + setState) establishes the correct
  // value for the very first render — the effect below only SUBSCRIBES to
  // later changes, each handled inside its own event-callback, never a
  // direct synchronous setState call in the effect body itself.
  const [canTilt, setCanTilt] = React.useState(() => typeof window !== "undefined" && window.matchMedia(FINE_POINTER_QUERY).matches);

  React.useEffect(() => {
    if (typeof window === "undefined") return;
    const mq = window.matchMedia(FINE_POINTER_QUERY);
    const onChange = () => setCanTilt(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const active = canTilt && !reduceMotion;

  const handlePointerEnter = React.useCallback(() => {
    if (!active || !ref.current) return;
    ref.current.dataset.tracking = "true";
    ref.current.style.setProperty("--spread", "24px");
  }, [active]);

  const handlePointerMove = React.useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (!active || !ref.current) return;
      const r = ref.current.getBoundingClientRect();
      const dx = (e.clientX - r.left) / r.width - 0.5;
      const dy = (e.clientY - r.top) / r.height - 0.5;
      // Visual review pass — scaled down proportionally to match the new,
      // shallower CSS rest default (app/globals.css's .tilt-layer, 30deg/
      // -16deg vs the reference's original 52deg/-32deg) so hovering
      // never makes the card jump from a gentle rest angle to the old,
      // much steeper reference range.
      ref.current.style.setProperty("--rx", `${28 - dy * 15}deg`);
      ref.current.style.setProperty("--rz", `${-16 + dx * 16}deg`);
      ref.current.style.setProperty("--sx", `${dx * 90}%`);
    },
    [active]
  );

  const handlePointerLeave = React.useCallback(() => {
    if (!ref.current) return;
    delete ref.current.dataset.tracking;
    ["--rx", "--rz", "--sx", "--spread"].forEach((p) => ref.current?.style.removeProperty(p));
  }, []);

  return (
    <div
      ref={ref}
      className={cn("tilt-scene", className)}
      onPointerEnter={handlePointerEnter}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      aria-hidden="false"
    >
      {children}
    </div>
  );
}
