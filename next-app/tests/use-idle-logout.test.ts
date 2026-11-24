import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useIdleLogout } from "@/hooks/use-idle-logout";
import { useAuthStore } from "@/stores/auth-store";
import * as authApi from "@/lib/api/auth";

// Idle logout (30 min) — real enforcement for LOGIN_EMAIL_CODE_MODE's
// companion spec item ("idle logout 30 min"). Fires via useLogout()
// (hooks/use-logout.ts), same shared action every other logout trigger
// uses — this test only checks the IDLE-TRIGGERING part, not useLogout's
// own behavior (already covered by tests/use-logout.test.ts).

const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

function wrapper({ children }: { children: React.ReactNode }) {
  const queryClient = new QueryClient();
  return React.createElement(QueryClientProvider, { client: queryClient }, children);
}

describe("useIdleLogout", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(authApi, "logout").mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    useAuthStore.setState({ accessToken: null, user: null });
  });

  it("does nothing while there is no logged-in user", () => {
    renderHook(() => useIdleLogout(), { wrapper });
    vi.advanceTimersByTime(31 * 60 * 1000);
    expect(authApi.logout).not.toHaveBeenCalled();
  });

  it("logs out after 30 minutes with zero activity", async () => {
    useAuthStore.getState().setSession("t", { username: "desk1", role: "desk1", name: "Desk One" });
    renderHook(() => useIdleLogout(), { wrapper });

    await vi.advanceTimersByTimeAsync(30 * 60 * 1000 + 1000);

    expect(authApi.logout).toHaveBeenCalled();
  });

  it("does NOT log out before 30 minutes", async () => {
    useAuthStore.getState().setSession("t", { username: "desk1", role: "desk1", name: "Desk One" });
    renderHook(() => useIdleLogout(), { wrapper });

    await vi.advanceTimersByTimeAsync(29 * 60 * 1000);

    expect(authApi.logout).not.toHaveBeenCalled();
  });

  it("a real activity event resets the idle timer", async () => {
    useAuthStore.getState().setSession("t", { username: "desk1", role: "desk1", name: "Desk One" });
    renderHook(() => useIdleLogout(), { wrapper });

    await vi.advanceTimersByTimeAsync(20 * 60 * 1000);
    window.dispatchEvent(new Event("mousemove"));
    await vi.advanceTimersByTimeAsync(20 * 60 * 1000); // 40 min total, but only 20 since the reset

    expect(authApi.logout).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(11 * 60 * 1000); // now 31 min since the last reset
    expect(authApi.logout).toHaveBeenCalled();
  });
});
