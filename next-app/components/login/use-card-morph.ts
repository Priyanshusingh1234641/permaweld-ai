"use client";
import * as React from "react";
import { useReducedMotion } from "motion/react";

export type MorphScreen = "login" | "chooseIdentity" | "reset" | "code";
export type MorphPhase = "idle" | "logo" | "expand";

// Owner request, 2026-11-30 — the card's branded transition between
// steps: (1) the old form fades + slides down (~200ms, handled by
// AnimatePresence's own exit variant on whatever was showing), (2) the
// card shrinks to a small square with the logo mark + a ripple pulse
// (~750ms total, the "logo" phase below), (3) the card expands back and
// the new form fades in (~350ms, the "expand" phase, then back to
// "idle"). ~1.3s total. Reduced motion collapses straight to a step
// change with no intermediate phase — AnimatePresence still cross-fades
// old/new content, just without the shrink/logo/ripple detour.
const SHRINK_MS = 200;
const LOGO_MS = 750;
const EXPAND_MS = 350;

export function useCardMorph(initial: MorphScreen) {
  const [screen, setScreen] = React.useState<MorphScreen>(initial);
  const [phase, setPhase] = React.useState<MorphPhase>("idle");
  const reducedMotion = useReducedMotion();
  const timers = React.useRef<ReturnType<typeof setTimeout>[]>([]);
  const pendingTarget = React.useRef<MorphScreen | null>(null);

  React.useEffect(
    () => () => {
      timers.current.forEach(clearTimeout);
    },
    []
  );

  function schedule(fn: () => void, delay: number) {
    const id = setTimeout(fn, delay);
    timers.current.push(id);
  }

  const goTo = React.useCallback(
    (next: MorphScreen) => {
      if (next === screen || next === pendingTarget.current) return;
      pendingTarget.current = next;

      if (reducedMotion) {
        setScreen(next);
        pendingTarget.current = null;
        return;
      }

      setPhase("logo");
      schedule(() => {
        setScreen(next);
        setPhase("expand");
      }, SHRINK_MS + LOGO_MS);
      schedule(() => {
        setPhase("idle");
        pendingTarget.current = null;
      }, SHRINK_MS + LOGO_MS + EXPAND_MS);
    },
    [screen, reducedMotion]
  );

  // An error that bounces the user back to a previous step (e.g. a
  // stale/invalid person choice) needs its message visible immediately,
  // not hidden behind the ~1.3s branded transition — this skips straight
  // to the target screen with no intermediate phase, same as the
  // reduced-motion path. Callers set this explicitly; it is never chosen
  // automatically by goTo() itself.
  const goToInstant = React.useCallback((next: MorphScreen) => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
    pendingTarget.current = null;
    setScreen(next);
    setPhase("idle");
  }, []);

  return { screen, phase, goTo, goToInstant, reducedMotion };
}
