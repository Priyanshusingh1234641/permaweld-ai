import { afterEach, describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import RootRedirectPage from "@/app/(dashboard)/page";
import { useAuthStore, ROLE_HOME } from "@/stores/auth-store";
import type { Role } from "@/types/auth";

// Phase 15 — User Journey Audit finding: "/" used to be a Server Component
// that unconditionally redirect()'d to "/dashboard" (md-only), so any
// authenticated desk1-4 user visiting the bare root was sent to /dashboard
// and immediately bounced again to /unavailable. This page now lives
// inside the (dashboard) route group (behind the same AuthGuard every
// other dashboard page uses) and sends each role to its own ROLE_HOME.
const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock }),
}));

const ALL_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];

afterEach(() => {
  replaceMock.mockClear();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("RootRedirectPage — app/(dashboard)/page.tsx", () => {
  it("does not redirect before a user is present (AuthGuard hasn't confirmed a session yet)", () => {
    render(<RootRedirectPage />);
    expect(replaceMock).not.toHaveBeenCalled();
  });

  for (const role of ALL_ROLES) {
    it(`sends ${role} to its own ROLE_HOME (${ROLE_HOME[role]}), never the md-only /dashboard fallback for other roles`, () => {
      useAuthStore.setState({ accessToken: "t", user: { username: `${role}.user`, role, name: role } });
      render(<RootRedirectPage />);
      expect(replaceMock).toHaveBeenCalledWith(ROLE_HOME[role]);
    });
  }

  it("never sends a desk role to /dashboard (the bug this fix closes)", () => {
    for (const role of ["desk1", "desk2", "desk3", "desk4"] as Role[]) {
      useAuthStore.setState({ accessToken: "t", user: { username: `${role}.user`, role, name: role } });
      render(<RootRedirectPage />);
    }
    expect(replaceMock).not.toHaveBeenCalledWith("/dashboard");
  });
});
