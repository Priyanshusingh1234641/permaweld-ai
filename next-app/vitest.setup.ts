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

// Voice Phase 4 (master task Part 7) — jsdom does not implement
// ResizeObserver at all either, needed by @radix-ui/react-scroll-area
// (components/ui/scroll-area.tsx, used by VoiceAssistant's Settings
// panel among others) — any test that mounts a component using
// ScrollArea throws "ResizeObserver is not defined" from a layout
// effect. Same behavior-neutral shape as the matchMedia polyfill above:
// a no-op implementation that satisfies the interface without reporting
// any real size changes — a component relying on ResizeObserver for
// actual layout measurement would need a real browser regardless; this
// only unblocks mounting/interacting with it in jsdom.
if (typeof window !== "undefined" && typeof window.ResizeObserver !== "function") {
  window.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}
