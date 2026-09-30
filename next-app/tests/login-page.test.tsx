import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import LoginPage from "@/app/login/page";
import * as authApi from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

// Phase 15 finding: a 429 from the login rate-limiter (server/src/index.ts's
// loginLimiter, 5 attempts/15min) was previously shown as "Invalid username
// or password" — misleading a rate-limited user into thinking their
// password was wrong. This locks in the honest distinction.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

afterEach(() => {
  vi.restoreAllMocks();
});

async function submit() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Username"), "someuser");
  await user.type(screen.getByLabelText("Password"), "somepassword");
  await user.click(screen.getByRole("button", { name: /sign in/i }));
}

describe("LoginPage error handling", () => {
  it("shows an honest rate-limit message for a 429, not 'invalid password'", async () => {
    vi.spyOn(authApi, "login").mockRejectedValue(new ApiError(429, { error: "Too many login attempts, try again later" }));
    renderWithQueryClient(<LoginPage />);
    await submit();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/too many login attempts/i);
    expect(alert.textContent).not.toMatch(/invalid username or password/i);
  });

  it("shows the generic invalid-credentials message for a real 401", async () => {
    vi.spyOn(authApi, "login").mockRejectedValue(new ApiError(401, { error: "Invalid credentials" }));
    renderWithQueryClient(<LoginPage />);
    await submit();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/invalid username or password/i);
  });

  it("shows the generic message for any other/unexpected error too (fail-safe default)", async () => {
    vi.spyOn(authApi, "login").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<LoginPage />);
    await submit();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/invalid username or password/i);
  });
});
