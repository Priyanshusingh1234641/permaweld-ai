import { afterEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useLogout } from "@/hooks/use-logout";
import { useAuthStore } from "@/stores/auth-store";
import * as authApi from "@/lib/api/auth";

// Phase 15 finding: logout previously never cleared the TanStack Query
// cache (app/providers.tsx's QueryClient is a module-level browser
// singleton). If a second user logged in on the same browser tab shortly
// after the first logged out, a query cached under the same key would be
// served stale — showing the previous user's data. This locks in the fix.

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("useLogout", () => {
  it("clears the real query cache, clears the session, and redirects to /login", async () => {
    vi.spyOn(authApi, "logout").mockResolvedValue(undefined);
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });

    const queryClient = new QueryClient();
    queryClient.setQueryData(["stock-intelligence"], { previousUsersData: true });
    expect(queryClient.getQueryData(["stock-intelligence"])).toBeDefined();

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(QueryClientProvider, { client: queryClient }, children);
    const { result } = renderHook(() => useLogout(), { wrapper });

    await result.current();

    await waitFor(() => {
      expect(queryClient.getQueryData(["stock-intelligence"])).toBeUndefined();
    });
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(pushMock).toHaveBeenCalledWith("/login");
  });
});
