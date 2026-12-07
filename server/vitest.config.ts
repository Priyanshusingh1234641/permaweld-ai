import { defineConfig } from "vitest/config";

// Added 2026-12-07 during the login-OTP incident fix.
//
// There was no config here at all, so the suite ran on vitest's 5s
// default testTimeout. Several app-level suites open with a cold
// `await import("../src/app")`, which pulls in every router and all
// their transitive dependencies — comfortably under 5s on an idle
// machine, but not when the worker pool is busy. Adding two test files
// to the run was enough to push three unrelated suites
// (app.cors, app.integration, app.securityHeaders) into timeouts, while
// every one of them still passed when run on its own.
//
// That is a fragile measurement, not a real failure: the assertions are
// about CORS headers, a 401, and a CSP header, none of which have any
// business being time-sensitive. A longer ceiling removes the
// false-failure mode without weakening anything — a genuinely hung test
// still fails, just 20s later.
export default defineConfig({
  test: {
    testTimeout: 20_000,
    hookTimeout: 20_000,
  },
});
