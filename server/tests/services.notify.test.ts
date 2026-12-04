import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// notify.ts is the single place a login code or an md "login blocked"
// alert is ever sent — both reuse the existing plain-text email path
// (fastapi_service/routers/notifications.py's /send-email ->
// report_sender.send_email_with_pdf), which already returns
// {success:false, message:"blocked: ..."} when a recipient can't
// actually receive mail. auth.routes.ts's own tests (routes.auth.test.ts)
// check that /login inspects that result correctly; these tests check
// notify.ts's own behavior in isolation, plus the exact email copy
// (spec item 5).

const pyClientPost = vi.fn();
const loadUsers = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...a: unknown[]) => pyClientPost(...a) },
}));

vi.mock("../src/auth/users", () => ({
  loadUsers: (...a: unknown[]) => loadUsers(...a),
}));

describe("notify — loginCodeEmailBody / sendLoginCode", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("the email body matches the spec text EXACTLY, with only the code substituted", async () => {
    const { loginCodeEmailBody } = await import("../src/services/notify");
    expect(loginCodeEmailBody("123456")).toBe(
      "Your Permaweld AI login code is 123456. Valid for 10 minutes. If this wasn't you, contact Priyanshu."
    );
  });

  // Owner request, 2026-12-04 (OTP Stage 2 prep) — sendLoginCode now
  // hits a SEPARATE, dedicated route (/notifications/send-login-code),
  // the only one the server allows to check the narrower
  // LOGIN_CODE_ALLOWED_RECIPIENTS allowlist — never the general
  // /notifications/send-email path every other sender (alertMd
  // included) still uses.
  it("sendLoginCode posts to the DEDICATED /notifications/send-login-code path (never /notifications/send-email), with a distinct from_name", async () => {
    pyClientPost.mockResolvedValue({ success: true, message: "sent" });
    const { sendLoginCode } = await import("../src/services/notify");

    const result = await sendLoginCode("desk1@permaweld.com", "654321");

    expect(pyClientPost).toHaveBeenCalledWith("/notifications/send-login-code", {
      to_email: "desk1@permaweld.com",
      subject: "Your Permaweld AI login code",
      body_text: "Your Permaweld AI login code is 654321. Valid for 10 minutes. If this wasn't you, contact Priyanshu.",
      from_name: "Permaweld Security",
    });
    expect(pyClientPost).not.toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(result).toEqual({ success: true, message: "sent" });
  });

  it("propagates a blocked result (allowlist/live-send-disabled) unchanged — the caller decides what to do", async () => {
    pyClientPost.mockResolvedValue({ success: false, message: "blocked: not in allowlist" });
    const { sendLoginCode } = await import("../src/services/notify");

    const result = await sendLoginCode("notallowed@example.com", "654321");

    expect(result).toEqual({ success: false, message: "blocked: not in allowlist" });
  });

  it("never throws even if the underlying call rejects — surfaces success:false instead", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { sendLoginCode } = await import("../src/services/notify");

    const result = await sendLoginCode("desk1@permaweld.com", "654321");

    expect(result.success).toBe(false);
  });
});

describe("notify — alertMd", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("notifies every ACTIVE md ACCOUNT's PEOPLE who have an email (multi-person accounts)", async () => {
    loadUsers.mockReturnValue({
      md1: { role: "md", active: true, people: [{ id: "p1", name: "Demo Person 02", email: "md1@permaweld.com" }] },
      md2: { role: "md", people: [{ id: "p1", name: "Demo Person 03", email: "md2@permaweld.com" }] },
      desk1: { role: "desk1", people: [{ id: "p1", name: "Lizo", email: "desk1@permaweld.com" }] },
    });
    pyClientPost.mockResolvedValue({ success: true, message: "sent" });
    const { alertMd } = await import("../src/services/notify");

    await alertMd("Login blocked for desk1: no email on file.");

    const recipients = pyClientPost.mock.calls.map((c) => c[1].to_emails[0]);
    expect(recipients.sort()).toEqual(["md1@permaweld.com", "md2@permaweld.com"]);
    // Only the login-code send itself gets "Permaweld Security" — an
    // alertMd notification keeps the default "Permaweld Reports" name
    // (no from_name field sent at all) exactly like it always has.
    expect(pyClientPost.mock.calls[0][1].from_name).toBeUndefined();
  });

  it("notifies EVERY person on an md account with an email — a shared login can be several real people", async () => {
    loadUsers.mockReturnValue({
      md1: { role: "md", people: [{ id: "p1", name: "Demo Person 02", email: "demo.person02@example.com" }, { id: "p2", name: "Priyanshu", email: "priya@permaweld.com" }] },
    });
    pyClientPost.mockResolvedValue({ success: true, message: "sent" });
    const { alertMd } = await import("../src/services/notify");

    await alertMd("test");

    const recipients = pyClientPost.mock.calls.map((c) => c[1].to_emails[0]);
    expect(recipients.sort()).toEqual(["demo.person02@example.com", "priya@permaweld.com"]);
  });

  it("skips a person with no email, and every person on a disabled md account", async () => {
    loadUsers.mockReturnValue({
      md1: { role: "md", people: [{ id: "p1", name: "Demo Person 02", email: "md1@permaweld.com" }, { id: "p2", name: "No Email Yet" }] },
      md3: { role: "md", active: false, people: [{ id: "p1", name: "Disabled Account Person", email: "md3@permaweld.com" }] },
    });
    pyClientPost.mockResolvedValue({ success: true, message: "sent" });
    const { alertMd } = await import("../src/services/notify");

    await alertMd("test");

    expect(pyClientPost).toHaveBeenCalledTimes(1);
    expect(pyClientPost.mock.calls[0][1].to_emails).toEqual(["md1@permaweld.com"]);
  });

  it("never throws, even if every send fails", async () => {
    loadUsers.mockReturnValue({ md1: { role: "md", email: "md1@permaweld.com" } });
    pyClientPost.mockRejectedValue(new Error("down"));
    const { alertMd } = await import("../src/services/notify");

    await expect(alertMd("test")).resolves.toBeUndefined();
  });

  it("never throws even if loadUsers itself throws", async () => {
    loadUsers.mockImplementation(() => {
      throw new Error("disk error");
    });
    const { alertMd } = await import("../src/services/notify");

    await expect(alertMd("test")).resolves.toBeUndefined();
  });

  // Owner request, 2026-12-04 (OTP Stage 2 prep) — alertMd must keep
  // using the general allowlist path, never the login-code-only route,
  // or an md-blocked-login alert would start checking LOGIN_CODE_
  // ALLOWED_RECIPIENTS too (a gate meant only for the code itself).
  it("never posts to the dedicated login-code route", async () => {
    loadUsers.mockReturnValue({ md1: { role: "md", active: true, people: [{ id: "p1", name: "Demo Person", email: "md1@permaweld.com" }] } });
    pyClientPost.mockResolvedValue({ success: true, message: "sent" });
    const { alertMd } = await import("../src/services/notify");

    await alertMd("test");

    expect(pyClientPost).not.toHaveBeenCalledWith("/notifications/send-login-code", expect.anything());
  });
});
