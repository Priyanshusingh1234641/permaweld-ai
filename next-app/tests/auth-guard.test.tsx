import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { AuthGuard } from "@/components/shared/auth-guard";
import { useAuthStore } from "@/stores/auth-store";
import * as authApi from "@/lib/api/auth";
import type { AuthSession } from "@/types/auth";

// Phase 86 Task 2 — AuthGuard's bootstrap effect (components/shared/
// auth-guard.tsx) calls refresh() and chains ONLY a .then() handler, with
// no .catch(): `refresh().then((session) => { ...; setBootstrapped(true); })`.
// setBootstrapped(true) is the ONLY way this component ever leaves its
// loading-spinner state (see the component's own `if (!bootstrapped ||
// !user) return <spinner>`). If the refresh() promise REJECTS for any
// reason (a network error, an aborted request, a CORS failure, a Next.js
// fetch-instrumentation throw) rather than resolving to null, that .then()
// callback never runs, bootstrapped stays false forever, and the user is
// stuck on an indefinite loading spinner with no recovery path short of a
// hard page reload — exactly the symptom Phase 85 observed on a direct
// route visit. This file proves that failure mode with real jsdom
// rendering (not a browser-automation session, which Phase 86's own
// investigation found to be unreliable for this kind of test) and locks
// in the fix.

const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

function makeSession(): AuthSession {
  return { accessToken: "tok-1", user: { username: "priya", role: "md", name: "Priya" } };
}

beforeEach(() => {
  replaceMock.mockClear();
  useAuthStore.setState({ accessToken: null, user: null });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AuthGuard — loading-state completion", () => {
  it("shows the loading spinner before refresh() resolves, then renders children once it resolves with a valid session", async () => {
    let resolveRefresh!: (session: AuthSession) => void;
    vi.spyOn(authApi, "refresh").mockReturnValue(new Promise((resolve) => { resolveRefresh = resolve; }));

    render(
      <AuthGuard>
        <div>dashboard content</div>
      </AuthGuard>
    );

    // Loading state: spinner visible, children not rendered, no redirect yet.
    expect(screen.queryByText("dashboard content")).not.toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();

    resolveRefresh(makeSession());

    await waitFor(() => expect(screen.getByText("dashboard content")).toBeInTheDocument());
    expect(replaceMock).not.toHaveBeenCalled();
  });
});

describe("AuthGuard — direct route access with a valid session (cookie-restored)", () => {
  it("bootstraps from refresh() alone, with no prior in-memory session, and renders children", async () => {
    vi.spyOn(authApi, "refresh").mockResolvedValue(makeSession());

    render(
      <AuthGuard>
        <div>dashboard content</div>
      </AuthGuard>
    );

    await waitFor(() => expect(screen.getByText("dashboard content")).toBeInTheDocument());
    expect(useAuthStore.getState().user?.username).toBe("priya");
  });
});

describe("AuthGuard — expired/unauthenticated session", () => {
  it("redirects to /login when refresh() resolves null (no valid refresh cookie)", async () => {
    vi.spyOn(authApi, "refresh").mockResolvedValue(null);

    render(
      <AuthGuard>
        <div>dashboard content</div>
      </AuthGuard>
    );

    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("dashboard content")).not.toBeInTheDocument();
  });
});

describe("AuthGuard — direct route access, root cause regression (Phase 85/86)", () => {
  it("a rejected refresh() promise still recovers to /login instead of hanging on the spinner forever (regression guard — this failed before the Phase 86 fix, with a real unhandled rejection)", async () => {
    vi.spyOn(authApi, "refresh").mockRejectedValue(new Error("network error"));

    render(
      <AuthGuard>
        <div>dashboard content</div>
      </AuthGuard>
    );

    // Give every pending microtask/macrotask a chance to settle.
    await new Promise((r) => setTimeout(r, 50));

    // Fixed behavior: must recover to the unauthenticated state and
    // redirect, never hang indefinitely on the spinner.
    expect(replaceMock).toHaveBeenCalledWith("/login");
    expect(screen.queryByText("dashboard content")).not.toBeInTheDocument();
  });

  it("a rejected refresh() never leaves a stale session rendered as authenticated", async () => {
    vi.spyOn(authApi, "refresh").mockRejectedValue(new Error("network error"));

    render(
      <AuthGuard>
        <div>dashboard content</div>
      </AuthGuard>
    );

    await waitFor(() => expect(replaceMock).toHaveBeenCalled());
    expect(useAuthStore.getState().user).toBeNull();
  });
});
