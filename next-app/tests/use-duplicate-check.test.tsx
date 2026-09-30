import { describe, expect, it, vi, afterEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { useDuplicateCheck } from "@/hooks/use-duplicate-check";
import * as dataEntryApi from "@/lib/api/data-entry";

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("useDuplicateCheck", () => {
  it("does not call the API when disabled", () => {
    const spy = vi.spyOn(dataEntryApi, "checkDuplicate");
    renderHook(() => useDuplicateCheck("sales", { client_name: "Acme" }, false));
    expect(spy).not.toHaveBeenCalled();
  });

  it("debounces before calling the API, then returns the real result", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const spy = vi.spyOn(dataEntryApi, "checkDuplicate").mockResolvedValue({ found: true, messages: ["Possible duplicate: Acme"] });

    const { result } = renderHook(() => useDuplicateCheck("sales", { client_name: "Acme" }, true));
    expect(spy).not.toHaveBeenCalled(); // not yet — still debouncing

    await vi.advanceTimersByTimeAsync(400);
    expect(spy).toHaveBeenCalledWith("sales", { client_name: "Acme" });

    await waitFor(() => expect(result.current?.found).toBe(true));
    expect(result.current?.messages).toEqual(["Possible duplicate: Acme"]);
  });

  it("never surfaces a stale result as a false negative on API failure", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(dataEntryApi, "checkDuplicate").mockRejectedValue(new Error("network"));

    const { result } = renderHook(() => useDuplicateCheck("billing", { invoice_no: "INV-1" }, true));
    await vi.advanceTimersByTimeAsync(400);
    await waitFor(() => expect(result.current).toBeNull());
  });
});
