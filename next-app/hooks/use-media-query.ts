"use client";
import * as React from "react";

// Master task Part 3 — a small, generic media-query hook (no existing
// one in the codebase, but the exact same lazy-initializer pattern
// components/motion/tilt-3d.tsx already established for its own
// (hover: hover) and (pointer: fine) check). SSR-safe: the lazy
// initializer establishes the correct value for the very first render
// (false on the server, the real value on the client); the effect below
// only SUBSCRIBES to later changes, never a direct synchronous setState
// call in the effect body itself.
export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = React.useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);

  React.useEffect(() => {
    if (typeof window === "undefined") return;
    const mql = window.matchMedia(query);
    const onChange = () => setMatches(mql.matches);
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, [query]);

  return matches;
}
