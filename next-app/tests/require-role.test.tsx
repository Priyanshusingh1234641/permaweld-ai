import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { RequireRole } from "@/components/shared/auth-guard";
import { useAuthStore } from "@/stores/auth-store";

const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

describe("RequireRole — Part 5 role-based navigation (UX only, backend stays authoritative)", () => {
  beforeEach(() => {
    replaceMock.mockClear();
    useAuthStore.setState({ accessToken: "t", user: null });
  });

  it("renders children when the user's real role is allowed", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    render(
      <RequireRole allow={["md"]}>
        <div>secret dashboard</div>
      </RequireRole>
    );
    expect(screen.getByText("secret dashboard")).toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();
  });

  it("does not render children and redirects to /unavailable for a disallowed role", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    render(
      <RequireRole allow={["md"]}>
        <div>secret dashboard</div>
      </RequireRole>
    );
    expect(screen.queryByText("secret dashboard")).not.toBeInTheDocument();
    expect(replaceMock).toHaveBeenCalledWith("/unavailable");
  });

  it("never invents a role not in the allow list, even to render nothing gracefully", () => {
    // No custom role handling exists — allow is checked verbatim against
    // the real role system's values only (md, desk1-4).
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    render(
      <RequireRole allow={["md", "desk1"]}>
        <div>content</div>
      </RequireRole>
    );
    expect(screen.queryByText("content")).not.toBeInTheDocument();
  });
});
