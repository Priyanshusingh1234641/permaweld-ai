import "@testing-library/jest-dom/vitest";

// jsdom does not implement window.matchMedia at all — needed by any
// component that checks a media query (e.g. components/motion/tilt-3d.tsx's
// (hover: hover) and (pointer: fine) check, motion/react's own
// useReducedMotion()). A standard, behavior-neutral jsdom-environment
// polyfill: always reports "no match" (matches: false) and a no-op
// listener API, never altering what a component actually renders — a
// motion/tilt component's own code decides what to do with that, same as
// it already does in a real browser that doesn't match the query.
if (typeof window !== "undefined" && typeof window.matchMedia !== "function") {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }) as unknown as MediaQueryList;
}
