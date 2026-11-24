import { afterEach, beforeEach, describe, expect, it } from "vitest";

// Mirrors agent_core/notifications/live_send_gate.py's own parsing of the
// SAME two env vars — used for the login chooser's "available" flag
// (server/src/routes/auth.routes.ts), not a security boundary itself.

const ORIGINAL_ENV = { ...process.env };

beforeEach(() => {
  delete process.env.LIVE_SEND_ENABLED;
  delete process.env.LIVE_SEND_ALLOWED_RECIPIENTS;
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
});
