import { afterEach, beforeEach, describe, expect, it } from "vitest";

// Mirrors agent_core/notifications/live_send_gate.py's own parsing of the
// SAME two env vars — used for the login chooser's "available" flag
// (server/src/routes/auth.routes.ts), not a security boundary itself.

const ORIGINAL_ENV = { ...process.env };

beforeEach(() => {
  delete process.env.LIVE_SEND_ENABLED;
  delete process.env.LIVE_SEND_ALLOWED_RECIPIENTS;
  delete process.env.LOGIN_CODE_ALLOWED_RECIPIENTS;
});

afterEach(() => {
  process.env = { ...ORIGINAL_ENV };
});

describe("isLiveSendEnabled", () => {
  it("is false when unset", async () => {
    const { isLiveSendEnabled } = await import("../src/services/liveSendGate");
    expect(isLiveSendEnabled()).toBe(false);
  });

  it('is true only for the literal string "true" (case-insensitive)', async () => {
    const { isLiveSendEnabled } = await import("../src/services/liveSendGate");
    process.env.LIVE_SEND_ENABLED = "TRUE";
    expect(isLiveSendEnabled()).toBe(true);
    process.env.LIVE_SEND_ENABLED = "false";
    expect(isLiveSendEnabled()).toBe(false);
    process.env.LIVE_SEND_ENABLED = "yes";
    expect(isLiveSendEnabled()).toBe(false);
  });
});

describe("isRecipientAllowed", () => {
  it("is false when the allowlist is unset (fails closed)", async () => {
    const { isRecipientAllowed } = await import("../src/services/liveSendGate");
    expect(isRecipientAllowed("anyone@example.com")).toBe(false);
  });

  it("is true for an exact, case-insensitive, trimmed match", async () => {
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "Priyanshu@Permaweld.com, other@x.com";
    const { isRecipientAllowed } = await import("../src/services/liveSendGate");
    expect(isRecipientAllowed("priyanshu@permaweld.com")).toBe(true);
    expect(isRecipientAllowed("  priyanshu@permaweld.com  ")).toBe(true);
  });

  it("is false for an address not on the list", async () => {
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    const { isRecipientAllowed } = await import("../src/services/liveSendGate");
    expect(isRecipientAllowed("someoneelse@permaweld.com")).toBe(false);
  });

  it("is false for an empty/undefined recipient", async () => {
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    const { isRecipientAllowed } = await import("../src/services/liveSendGate");
    expect(isRecipientAllowed(undefined)).toBe(false);
    expect(isRecipientAllowed("")).toBe(false);
  });
});

describe("canReceiveLoginCode", () => {
  it("requires BOTH live-send enabled AND the recipient allowlisted", async () => {
    const { canReceiveLoginCode } = await import("../src/services/liveSendGate");

    process.env.LIVE_SEND_ENABLED = "false";
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    expect(canReceiveLoginCode("priyanshu@permaweld.com")).toBe(false);

    process.env.LIVE_SEND_ENABLED = "true";
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "";
    expect(canReceiveLoginCode("priyanshu@permaweld.com")).toBe(false);

    process.env.LIVE_SEND_ENABLED = "true";
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    expect(canReceiveLoginCode("priyanshu@permaweld.com")).toBe(true);
  });

  it("is false for a person with no email at all", async () => {
    process.env.LIVE_SEND_ENABLED = "true";
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    const { canReceiveLoginCode } = await import("../src/services/liveSendGate");

    expect(canReceiveLoginCode(undefined)).toBe(false);
  });

  // Urgent fix, 2026-12-04 — real incident: Stage 2 put lijo/manikantan/
  // jagdish/manju ONLY in LOGIN_CODE_ALLOWED_RECIPIENTS (never in the
  // general LIVE_SEND_ALLOWED_RECIPIENTS, which stays priyanshu-only by
  // design), and canReceiveLoginCode() — used for the picker's
  // "available" flag — only ever checked the general list, so all 4
  // showed up greyed out even though the real send already worked for
  // them. This must check the UNION, same as the Python-side
  // is_recipient_allowed_for_login_code() the dedicated /send-login-code
  // route actually uses.
  it("an address ONLY in LOGIN_CODE_ALLOWED_RECIPIENTS (never the general allowlist) is still selectable", async () => {
    process.env.LIVE_SEND_ENABLED = "true";
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    process.env.LOGIN_CODE_ALLOWED_RECIPIENTS = "lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com";
    const { canReceiveLoginCode } = await import("../src/services/liveSendGate");

    expect(canReceiveLoginCode("lijo@permaweld.com")).toBe(true);
    expect(canReceiveLoginCode("manikantan@permaweld.com")).toBe(true);
    expect(canReceiveLoginCode("jagdish@permaweld.com")).toBe(true);
    expect(canReceiveLoginCode("manju@permaweld.com")).toBe(true);
    // priyanshu is still covered too (via the general list) — the union,
    // not a replacement.
    expect(canReceiveLoginCode("priyanshu@permaweld.com")).toBe(true);
    // someone on NEITHER list is still correctly blocked.
    expect(canReceiveLoginCode("raghavendra@permaweld.com")).toBe(false);
  });

  it("still requires LIVE_SEND_ENABLED even when the address is in LOGIN_CODE_ALLOWED_RECIPIENTS", async () => {
    process.env.LIVE_SEND_ENABLED = "false";
    process.env.LOGIN_CODE_ALLOWED_RECIPIENTS = "lijo@permaweld.com";
    const { canReceiveLoginCode } = await import("../src/services/liveSendGate");

    expect(canReceiveLoginCode("lijo@permaweld.com")).toBe(false);
  });
});

describe("isRecipientAllowedForLoginCode", () => {
  it("is the union of both allowlists", async () => {
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    process.env.LOGIN_CODE_ALLOWED_RECIPIENTS = "lijo@permaweld.com";
    const { isRecipientAllowedForLoginCode } = await import("../src/services/liveSendGate");

    expect(isRecipientAllowedForLoginCode("priyanshu@permaweld.com")).toBe(true);
    expect(isRecipientAllowedForLoginCode("lijo@permaweld.com")).toBe(true);
    expect(isRecipientAllowedForLoginCode("someone-else@permaweld.com")).toBe(false);
  });

  it("the GENERAL isRecipientAllowed() must stay unaffected by LOGIN_CODE_ALLOWED_RECIPIENTS — every other sender's own gate", async () => {
    process.env.LIVE_SEND_ALLOWED_RECIPIENTS = "priyanshu@permaweld.com";
    process.env.LOGIN_CODE_ALLOWED_RECIPIENTS = "lijo@permaweld.com";
    const { isRecipientAllowed } = await import("../src/services/liveSendGate");

    expect(isRecipientAllowed("lijo@permaweld.com")).toBe(false);
    expect(isRecipientAllowed("priyanshu@permaweld.com")).toBe(true);
  });
});
