import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { renderHook } from "@testing-library/react";
import { usePeriodStore, usePeriodSelection } from "@/stores/period-store";

describe("period-store", () => {
  beforeEach(() => {
    window.localStorage.removeItem("permaweld-period-store-v1");
    usePeriodStore.setState({ quickPick: "this_fy", customRange: null });
  });

  afterEach(() => {
    window.localStorage.removeItem("permaweld-period-store-v1");
  });

  it('defaults to "this_fy"', () => {
    expect(usePeriodStore.getState().quickPick).toBe("this_fy");
  });

  it("setQuickPick updates the selection", () => {
    usePeriodStore.getState().setQuickPick("last_month");
    expect(usePeriodStore.getState().quickPick).toBe("last_month");
  });

  it("setCustomRange also switches quickPick to custom", () => {
    usePeriodStore.getState().setCustomRange({ from: "2026-06-01", to: "2026-06-15" });
    const state = usePeriodStore.getState();
    expect(state.quickPick).toBe("custom");
    expect(state.customRange).toEqual({ from: "2026-06-01", to: "2026-06-15" });
  });

  it("getSelection resolves the current pick against today's real date", () => {
    usePeriodStore.getState().setQuickPick("this_fy");
    const selection = usePeriodStore.getState().getSelection();
    expect(selection.quickPick).toBe("this_fy");
    expect(selection.range.from.endsWith("-04-01")).toBe(true);
  });

  // Real bug, found live 2026-12-04: usePeriodStore((s) => s.getSelection())
  // called inside a real component threw "Maximum update depth exceeded"
  // — getSelection() returns a brand-new object every render, which
  // useSyncExternalStore's Object.is comparison always sees as
  // "changed." usePeriodSelection() (memoized on the two primitive/
  // stable-reference fields) must render cleanly, with a stable object
  // identity across re-renders when the choice hasn't changed.
  it("usePeriodSelection renders without an infinite update loop and keeps a stable reference across unrelated re-renders", () => {
    const { result, rerender } = renderHook(() => usePeriodSelection());
    const first = result.current;
    rerender();
    expect(result.current).toBe(first); // same object reference — memoized correctly
    expect(result.current.quickPick).toBe("this_fy");
  });

  it("usePeriodSelection returns a NEW object only when the underlying choice actually changes", () => {
    const { result, rerender } = renderHook(() => usePeriodSelection());
    const first = result.current;
    usePeriodStore.getState().setQuickPick("last_month");
    rerender();
    expect(result.current).not.toBe(first);
    expect(result.current.quickPick).toBe("last_month");
  });

  it("persists the choice across a fresh read of the same localStorage key", async () => {
    usePeriodStore.getState().setQuickPick("last_fy");
    // Zustand's persist middleware writes asynchronously (microtask) —
    // give it a tick before asserting the write landed.
    await new Promise((r) => setTimeout(r, 0));
    const raw = window.localStorage.getItem("permaweld-period-store-v1");
    expect(raw).toBeTruthy();
    const parsed = JSON.parse(raw!);
    expect(parsed.state.quickPick).toBe("last_fy");
    // Only the choice persists — never a resolved/cached date range.
    expect(parsed.state).not.toHaveProperty("range");
  });
});
