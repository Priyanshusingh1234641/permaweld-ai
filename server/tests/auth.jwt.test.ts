import { describe, expect, it } from "vitest";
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
