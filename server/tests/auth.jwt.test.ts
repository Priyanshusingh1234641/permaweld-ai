import { describe, expect, it } from "vitest";
import jwt from "jsonwebtoken";
import { signRefreshToken, verifyRefreshToken } from "../src/auth/jwt";

// Real signing/verification against the real JWT_REFRESH_SECRET (loaded
// from the real .env via config/env.ts), matching
// tests/middleware.auth.test.ts's own "real round trip, not a mock"
// convention. tokenVersion is what routes/auth.routes.ts's /refresh uses
// to invalidate a session after a password reset (auth/users.ts's
// resetUserPassword()).

describe("signRefreshToken / verifyRefreshToken — tokenVersion round trip", () => {
  it("round-trips the exact tokenVersion it was signed with", () => {
    const token = signRefreshToken("desk4", 3);
    const claims = verifyRefreshToken(token);
    expect(claims.username).toBe("desk4");
    expect(claims.tokenVersion).toBe(3);
  });

  it("defaults tokenVersion to 0 when the caller omits it", () => {
    const token = signRefreshToken("desk4");
    const claims = verifyRefreshToken(token);
    expect(claims.tokenVersion).toBe(0);
  });

  it("two tokens signed with different versions are distinguishable", () => {
    const before = signRefreshToken("desk4", 1);
    const after = signRefreshToken("desk4", 2);
    expect(verifyRefreshToken(before).tokenVersion).toBe(1);
    expect(verifyRefreshToken(after).tokenVersion).toBe(2);
  });
});

// Idle logout backstop — routes/auth.routes.ts's /refresh checks this.
describe("signRefreshToken / verifyRefreshToken — lastActivityAt round trip", () => {
  it("defaults lastActivityAt to the current time when the caller omits it", () => {
    const before = Date.now();
    const token = signRefreshToken("desk4", 0);
    const claims = verifyRefreshToken(token);
    expect(claims.lastActivityAt).toBeGreaterThanOrEqual(before);
    expect(claims.lastActivityAt).toBeLessThanOrEqual(Date.now());
  });

  it("round-trips an explicit lastActivityAt exactly", () => {
    const timestamp = Date.now() - 20 * 60 * 1000;
    const token = signRefreshToken("desk4", 0, timestamp);
    expect(verifyRefreshToken(token).lastActivityAt).toBe(timestamp);
  });

  it("treats a token with no lastActivityAt claim at all (minted before this fix) as currently active, not instantly idle-expired", async () => {
    const { env } = await import("../src/config/env");
    const legacyToken = jwt.sign({ username: "desk4", tokenVersion: 0 }, env.jwtRefreshSecret, { expiresIn: "7d" });
    const claims = verifyRefreshToken(legacyToken);
    expect(claims.lastActivityAt).toBeGreaterThan(Date.now() - 5000);
  });
});
