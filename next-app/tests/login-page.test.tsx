import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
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

// Email-code login verification (LOGIN_EMAIL_CODE_MODE) — /login can
// return {pendingTwoFactor, loginToken} instead of a real session.
describe("LoginPage — email-code verification step", () => {
  it("shows the code-entry form when login returns pendingTwoFactor, never a session yet", async () => {
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    renderWithQueryClient(<LoginPage />);
    await submit();

    // Timeout bumped from the default ~1000ms: the glassy redesign's
    // branded step transition (app/login/use-card-morph.ts) deliberately
    // takes ~1.3s end to end before the next step's content is in the
    // DOM — a real, intentional UI delay, not test flakiness.
    expect(await screen.findByLabelText("Login code", undefined, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.queryByLabelText("Username")).not.toBeInTheDocument();
  });

  it("verifying the correct code completes the session and navigates", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    vi.spyOn(authApi, "verifyCode").mockResolvedValue({ accessToken: "tok-1", user: { username: "desk1", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code", undefined, { timeout: 2000 });

    await user.type(screen.getByLabelText("Login code"), "123456");
    await user.click(screen.getByRole("button", { name: /verify & continue/i }));

    await vi.waitFor(() => expect(authApi.verifyCode).toHaveBeenCalledWith("a-login-token", "123456"));
  });

  it("an incorrect code shows the server's own error message", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    vi.spyOn(authApi, "verifyCode").mockRejectedValue(new ApiError(401, { error: "Incorrect code." }));
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code", undefined, { timeout: 2000 });

    await user.type(screen.getByLabelText("Login code"), "000000");
    await user.click(screen.getByRole("button", { name: /verify & continue/i }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/incorrect code/i);
  });

  it("Resend code calls the real API and shows a confirmation", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    vi.spyOn(authApi, "resendCode").mockResolvedValue({ status: "ok" });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: /resend code/i }));

    expect(await screen.findByText(/a new code has been sent/i)).toBeInTheDocument();
    expect(authApi.resendCode).toHaveBeenCalledWith("a-login-token");
  });

  it("a throttled resend shows the server's own cooldown message", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    vi.spyOn(authApi, "resendCode").mockRejectedValue(new ApiError(429, { error: "Please wait 42s before requesting another code." }));
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: /resend code/i }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/wait 42s/i);
  });
});

// Multi-person accounts — "Who are you?" when /login returns
// {chooseIdentity, accountToken, people} instead of a session/code.
describe("LoginPage — multi-person 'Who are you?' step", () => {
  it("shows a button per person, never the username/password form, when login returns chooseIdentity", async () => {
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }, { id: "p2", name: "Priyanshu", available: true }],
    });
    renderWithQueryClient(<LoginPage />);
    await submit();

    expect(await screen.findByText("Who are you?", undefined, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Demo Person 02" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Priyanshu" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Username")).not.toBeInTheDocument();
  });

  it("disables an unavailable person's button, with a tooltip, never the available one", async () => {
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }, { id: "p2", name: "No Email Yet", available: false }],
    });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByText("Who are you?", undefined, { timeout: 2000 });

    expect(screen.getByRole("button", { name: "Demo Person 02" })).not.toBeDisabled();
    const unavailable = screen.getByRole("button", { name: "No Email Yet" });
    expect(unavailable).toBeDisabled();
    expect(unavailable).toHaveAttribute("title", "Not available — contact your administrator");
  });

  it("choosing a person that needs a code shows the code-entry step", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }],
    });
    vi.spyOn(authApi, "choosePerson").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByText("Who are you?", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: "Demo Person 02" }));

    await waitFor(() => expect(authApi.choosePerson).toHaveBeenCalledWith("an-account-token", "p1"));
    // Timeout bumped from the default ~1000ms: the glassy redesign's
    // branded step transition (app/login/use-card-morph.ts) deliberately
    // takes ~1.3s end to end before the next step's content is in the
    // DOM — a real, intentional UI delay, not test flakiness.
    expect(await screen.findByLabelText("Login code", undefined, { timeout: 2000 })).toBeInTheDocument();
  });

  it("choosing a person that needs no code (mode off / trusted device) completes the session directly", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }],
    });
    vi.spyOn(authApi, "choosePerson").mockResolvedValue({ accessToken: "tok-1", user: { username: "md", role: "md", name: "Demo Person 02" } });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByText("Who are you?", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: "Demo Person 02" }));

    await waitFor(() => expect(screen.queryByText("Who are you?")).not.toBeInTheDocument());
  });

  it("a failed choice returns to the username/password form with an error", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }],
    });
    vi.spyOn(authApi, "choosePerson").mockRejectedValue(new ApiError(400, { error: "Invalid selection — please log in again." }));
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByText("Who are you?", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: "Demo Person 02" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/invalid selection/i);
    expect(screen.getByLabelText("Username")).toBeInTheDocument();
  });
});

// Locks in the one hard constraint this whole redesign had to respect:
// every auth call still goes out with the exact same arguments as
// before — the visual rewrite never touched request shapes.
describe("LoginPage — auth request payloads are unchanged by the redesign", () => {
  it("login() is called with exactly (username, password)", async () => {
    const loginSpy = vi.spyOn(authApi, "login").mockResolvedValue({
      accessToken: "t",
      user: { username: "someuser", role: "desk1", name: "Someuser" },
    });
    renderWithQueryClient(<LoginPage />);
    await submit();

    expect(loginSpy).toHaveBeenCalledWith("someuser", "somepassword");
    expect(loginSpy.mock.calls[0]).toHaveLength(2);
  });

  it("verifyCode() is called with exactly (loginToken, code)", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    const verifySpy = vi.spyOn(authApi, "verifyCode").mockResolvedValue({
      accessToken: "t",
      user: { username: "desk1", role: "desk1", name: "Desk One" },
    });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code", undefined, { timeout: 2000 });

    await user.type(screen.getByLabelText("Login code"), "123456");
    await user.click(screen.getByRole("button", { name: /verify & continue/i }));

    await vi.waitFor(() => expect(verifySpy).toHaveBeenCalled());
    expect(verifySpy).toHaveBeenCalledWith("a-login-token", "123456");
    expect(verifySpy.mock.calls[0]).toHaveLength(2);
  });

  it("resendCode() is called with exactly (loginToken)", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    const resendSpy = vi.spyOn(authApi, "resendCode").mockResolvedValue({ status: "ok" });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByLabelText("Login code", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: /resend code/i }));

    expect(resendSpy).toHaveBeenCalledWith("a-login-token");
    expect(resendSpy.mock.calls[0]).toHaveLength(1);
  });

  it("choosePerson() is called with exactly (accountToken, personId)", async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, "login").mockResolvedValue({
      chooseIdentity: true,
      accountToken: "an-account-token",
      people: [{ id: "p1", name: "Demo Person 02", available: true }],
    });
    const chooseSpy = vi.spyOn(authApi, "choosePerson").mockResolvedValue({ pendingTwoFactor: true, loginToken: "a-login-token" });
    renderWithQueryClient(<LoginPage />);
    await submit();
    await screen.findByText("Who are you?", undefined, { timeout: 2000 });

    await user.click(screen.getByRole("button", { name: "Demo Person 02" }));

    await waitFor(() => expect(chooseSpy).toHaveBeenCalled());
    expect(chooseSpy).toHaveBeenCalledWith("an-account-token", "p1");
    expect(chooseSpy.mock.calls[0]).toHaveLength(2);
  });
});
