// INCIDENT, 2026-12-07 — the login-code send path produced no record of
// any kind, so "the OTP never arrived" could not be answered from logs.
// These tests cover the observer that closes that gap.
//
// Fully hermetic: recordAudit and the email sender are both mocked, so
// nothing is written to the real audit log and no mail is ever sent.
import { beforeEach, describe, expect, it, vi } from "vitest";

const recordAudit = vi.fn().mockResolvedValue(undefined);
const sendPlainEmailTo = vi.fn().mockResolvedValue({ success: true, message: "ok" });

vi.mock("../src/services/auditLog", () => ({ recordAudit }));
vi.mock("../src/services/notify", () => ({ sendPlainEmailTo }));

let observeLoginCodeSend: typeof import("../src/services/loginCodeObserver").observeLoginCodeSend;
let resetLoginCodeAlertThrottle: typeof import("../src/services/loginCodeObserver").resetLoginCodeAlertThrottle;
let maskEmail: typeof import("../src/services/loginCodeObserver").maskEmail;
let ALERT_RECIPIENT: string;
let ALERT_THROTTLE_MS: number;

beforeEach(async () => {
  vi.clearAllMocks();
  const mod = await import("../src/services/loginCodeObserver");
  observeLoginCodeSend = mod.observeLoginCodeSend;
  resetLoginCodeAlertThrottle = mod.resetLoginCodeAlertThrottle;
  maskEmail = mod.maskEmail;
  ALERT_RECIPIENT = mod.ALERT_RECIPIENT;
  ALERT_THROTTLE_MS = mod.ALERT_THROTTLE_MS;
  resetLoginCodeAlertThrottle();
});

const OK = { success: true, message: "Email sent to mani@permaweld.com" };
const FAILED = { success: false, message: "blocked: not in allowlist" };

describe("Every login-code send is recorded", () => {
  it("audits a successful send", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", OK);
    expect(recordAudit).toHaveBeenCalledWith("desk2", "login.code_sent", expect.objectContaining({ success: true }));
  });

  it("audits a failed send under its own distinct action", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", FAILED);
    expect(recordAudit).toHaveBeenCalledWith(
      "desk2",
      "login.code_send_failed",
      expect.objectContaining({ success: false, message: "blocked: not in allowlist" })
    );
  });

  it("never records the recipient's full address", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", OK);
    const details = JSON.stringify(recordAudit.mock.calls[0]?.[2]);
    expect(details).not.toContain("manikantan@permaweld.com");
    expect(details).toContain("man***@permaweld.com");
  });

  it("masks like report_sender does — first 3 characters, domain kept", () => {
    expect(maskEmail("manikantan@permaweld.com")).toBe("man***@permaweld.com");
    expect(maskEmail("not-an-email")).toBe("***");
  });
});

describe("A failed send alerts the owner", () => {
  it("emails the owner, and only the owner", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", FAILED);
    expect(sendPlainEmailTo).toHaveBeenCalledTimes(1);
    expect(sendPlainEmailTo.mock.calls[0][0]).toBe(ALERT_RECIPIENT);
    expect(ALERT_RECIPIENT).toBe("priyanshu@permaweld.com");
  });

  it("does not alert on a successful send", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", OK);
    expect(sendPlainEmailTo).not.toHaveBeenCalled();
  });

  it("never puts the staff member's full address in the alert", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", FAILED);
    const body = sendPlainEmailTo.mock.calls[0].join(" ");
    expect(body).not.toContain("manikantan@permaweld.com");
    expect(body).toContain("man***@permaweld.com");
  });

  it("says why it failed, so the alert is actionable on its own", async () => {
    await observeLoginCodeSend("desk2", "manikantan@permaweld.com", FAILED);
    expect(sendPlainEmailTo.mock.calls[0].join(" ")).toContain("blocked: not in allowlist");
  });
});

describe("Alerts are throttled so an outage cannot flood the inbox", () => {
  it("alerts immediately on the first failure", async () => {
    await observeLoginCodeSend("desk2", "a@permaweld.com", FAILED, 1_000_000);
    expect(sendPlainEmailTo).toHaveBeenCalledTimes(1);
  });

  it("suppresses a second alert inside the throttle window", async () => {
    await observeLoginCodeSend("desk2", "a@permaweld.com", FAILED, 1_000_000);
    await observeLoginCodeSend("desk1", "b@permaweld.com", FAILED, 1_000_000 + ALERT_THROTTLE_MS - 1);
    expect(sendPlainEmailTo).toHaveBeenCalledTimes(1);
  });

  it("alerts again once the window has passed", async () => {
    await observeLoginCodeSend("desk2", "a@permaweld.com", FAILED, 1_000_000);
    await observeLoginCodeSend("desk1", "b@permaweld.com", FAILED, 1_000_000 + ALERT_THROTTLE_MS);
    expect(sendPlainEmailTo).toHaveBeenCalledTimes(2);
  });

  it("still audits EVERY failure, even the ones whose alert is throttled", async () => {
    await observeLoginCodeSend("desk2", "a@permaweld.com", FAILED, 1_000_000);
    await observeLoginCodeSend("desk1", "b@permaweld.com", FAILED, 1_000_000 + 5);
    expect(recordAudit).toHaveBeenCalledTimes(2);
    expect(sendPlainEmailTo).toHaveBeenCalledTimes(1);
  });
});

describe("Observability must never block a login", () => {
  it("does not throw when the audit write fails", async () => {
    recordAudit.mockRejectedValueOnce(new Error("disk full"));
    await expect(observeLoginCodeSend("desk2", "a@permaweld.com", OK)).resolves.toBeUndefined();
  });

  it("does not throw when the alert email itself fails", async () => {
    sendPlainEmailTo.mockRejectedValueOnce(new Error("smtp down"));
    await expect(observeLoginCodeSend("desk2", "a@permaweld.com", FAILED)).resolves.toBeUndefined();
  });
});
