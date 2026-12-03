// A DEDICATED file, deliberately separate from login-page.test.tsx —
// motion/react's useReducedMotion() (re-exported straight from
// framer-motion, node_modules/motion/node_modules/framer-motion) lazily
// reads window.matchMedia exactly ONCE per process and caches the
// result forever (motionDom.hasReducedMotionListener.current) —
// overriding matchMedia in a beforeEach is too late once any EARLIER
// test in the same file has already rendered a component that calls it
// (confirmed: login-page.test.tsx's many other describe blocks all do,
// via use-card-morph.ts). Vitest gives each test FILE its own fresh
// module registry, so setting the override here, at module scope,
// before anything is imported that could trigger that lazy init, is the
// only reliable way to exercise this path.
//
// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";

window.matchMedia = ((query: string) => ({
  matches: query.includes("prefers-reduced-motion"),
  media: query,
  onchange: null,
  addListener: () => {},
  removeListener: () => {},
  addEventListener: () => {},
  removeEventListener: () => {},
  dispatchEvent: () => false,
})) as unknown as typeof window.matchMedia;

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import LoginPage from "@/app/login/page";
import * as authApi from "@/lib/api/auth";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

async function submit() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Username"), "someuser");
  await user.type(screen.getByLabelText("Password"), "somepassword");
  await user.click(screen.getByRole("button", { name: /sign in/i }));
}

describe("LoginPage — prefers-reduced-motion", () => {
  it("switches to the next step immediately, well within the DEFAULT findBy timeout", async () => {
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }],
    });
    renderWithQueryClient(<LoginPage />);
    await submit();

    // No bumped timeout here, on purpose — this is exactly what would
    // time out if reduced motion weren't honored (see
    // login-page.test.tsx's own equivalent assertions, which DO need a
    // bumped timeout under full motion).
    expect(await screen.findByText("Who are you?")).toBeInTheDocument();
  });

  it("completing a login-code step also resolves immediately under reduced motion", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    vi.spyOn(authApi, "verifyCode").mockResolvedValue({
      accessToken: "tok-1",
      user: { username: "desk1", role: "desk1", name: "Desk One" },
    });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code");

    await user.type(screen.getByLabelText("Login code"), "123456");
    await user.click(screen.getByRole("button", { name: /verify & continue/i }));

    await vi.waitFor(() => expect(authApi.verifyCode).toHaveBeenCalledWith("a-login-token", "123456"));
  });

  it("the 'Back to sign in' reverse transition also resolves immediately", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code");

    await user.click(screen.getByRole("button", { name: /back to sign in/i }));

    expect(await screen.findByLabelText("Username")).toBeInTheDocument();
  });
});
