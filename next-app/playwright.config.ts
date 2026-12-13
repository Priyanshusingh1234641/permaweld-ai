import { defineConfig, devices } from "@playwright/test";

// PermaBot analyst mode, 2026-12-13 — the first Playwright config in this
// repo. `@playwright/test` was already a devDependency but nothing used
// it; the vitest suite covers components in jsdom, which cannot render a
// real chart (recharts measures its container, and jsdom reports 0x0) and
// cannot produce a screenshot.
//
// WHY THE NETWORK IS STUBBED, AND WHAT THAT DOES AND DOES NOT PROVE.
// These specs drive the REAL built Next.js app: the real routes, the real
// AuthGuard, the real chat panel, the real voice dock, the real recharts
// rendering. Only two HTTP responses are intercepted — POST
// /api/auth/refresh (so a session exists without a credential) and POST
// /api/ai/chat (so the assertions are deterministic and no real Claude
// call is billed per run). That makes this a genuine test of the
// RENDERING contract and no test at all of the browser->Express->FastAPI
// transport; that half was verified separately by driving
// agent_core.llm.service.ask_business_question() live against the real
// Claude API and the real analytics store (see
// reference/PERMABOT_ANALYST_REPORT.md for those runs and their figures).
//
// Deliberately no `webServer` block: `next start` is already running on
// this machine as a long-lived background process (see the project
// CLAUDE.md), and having Playwright try to start a second one on the same
// port would fail confusingly rather than helpfully.
export default defineConfig({
  testDir: "./e2e",
  // One worker, no retries: these specs write screenshots to a fixed
  // path that a human reads afterwards, so a flaky re-run silently
  // replacing a screenshot would be worse than a visible failure.
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  timeout: 30_000,
  use: {
    baseURL: process.env.PERMABOT_E2E_BASE_URL ?? "http://localhost:3000",
    trace: "off",
    screenshot: "off",
  },
  projects: [
    // Desktop and a real phone viewport — the owner asked for charts
    // "readable on mobile", which is a claim worth a screenshot rather
    // than an assertion.
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 900 } } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
});
