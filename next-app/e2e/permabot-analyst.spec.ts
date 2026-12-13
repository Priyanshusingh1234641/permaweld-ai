import { expect, test, type Page, type Route } from "@playwright/test";
import { mkdirSync } from "fs";
import { resolve } from "path";

// PermaBot analyst mode, 2026-12-13 — the owner's Part 4 requirement:
// "Playwright test: ask by text and by voice transcript, screenshot
// answer with chart into reference/screenshots/permabot_analyst/."
//
// WHAT THIS TESTS. The real built Next.js app, the real AuthGuard, the
// real Ask Business AI panel, the real voice dock, and the real recharts
// rendering — which is the half the vitest suite cannot cover, because
// jsdom reports a 0x0 container and recharts then draws nothing.
//
// WHAT IS STUBBED, AND WHY. Two HTTP responses: POST /api/auth/refresh,
// so a session exists without a credential (test_qa's password is not
// available to this process, and the project CLAUDE.md forbids printing
// a plaintext one), and the two chat endpoints, so the assertions are
// deterministic and no real Claude call is billed on every run. The
// stubbed answer below is NOT invented for the test — it is the real
// answer and the real chart spec captured from a live run of
// agent_core.llm.service.ask_business_question() against the real Claude
// API and the real analytics store, figures and all.
//
// So this proves "a real analysis answer renders correctly, in both
// panels, on desktop and mobile". It does not prove the
// browser->Express->FastAPI transport; that was verified separately and
// is written up in reference/PERMABOT_ANALYST_REPORT.md.

const SCREENSHOT_DIR = resolve(__dirname, "../../reference/screenshots/permabot_analyst");

// Captured verbatim from the live run on 2026-12-13. Every figure here
// came back from a real guarded SELECT over the real analytics store.
const LIVE_ANSWER = `## Sales did not drop this year — on a like-for-like basis, sales are up 8.3%

The current fiscal year (2026-27) is still incomplete: data runs only to 9-Dec-2026. Comparing it against a full prior year would make any business look like it fell. On the same date range in both years:

| Period | Sales | Vouchers |
|---|---|---|
| This FY, 1-Apr-2026 to 9-Dec-2026 | ₹8,63,91,585 | 436 |
| Last FY, 1-Apr-2025 to 9-Dec-2025 | ₹7,97,81,222 | 440 |
| **Change** | **+₹66,10,363 (+8.3%)** | −4 |

**Why**

- Observed fact: 65 customers who bought in this window last year have not bought at all this year — ₹88,17,921 of business that did not repeat.
- Observed fact: 91 new customers brought in ₹2,87,52,933, which more than offset that.
- Reasonable interpretation: growth is being carried by new-customer acquisition rather than by retention of the existing base.

**Suggestions**

- Follow up SILVER SPARK APPAREL LTD., ₹24,19,000 last year and nothing this year.
- Review the VALVES group — down ₹22,81,978 year on year on the same dates.
- Chase the ₹10,19,279 pending beyond 90 days before it ages further.

How calculated: v_sales_vouchers and v_sales_lines, 1 Apr - 9 Dec both years · Tally data up to 9 December 2026`;

// Also captured from that live run — the model's own render_chart call.
const LIVE_CHART = {
  chart_type: "bar",
  title: "Product Group-wise Sales Change (YoY, Apr 1 - Dec 9)",
  unit: "rupees",
  labels: ["VALVES", "OMEGA", "TLV Traps", "Finalloy", "Primary", "CTRL", "Services", "MAGNA"],
  values: [-2281977.68, -1269712.82, -382837.73, -19650.0, 183000.0, 1194804.0, 3398094.47, 4812783.99],
  series_label: "Change vs last year",
  source: "v_sales_lines, FY2026-27 vs FY2025-26, same date range (1 Apr - 9 Dec)",
};

const LIVE_TREND_CHART = {
  chart_type: "line",
  title: "Month-wise Sales Trend, FY 2026-27 (Apr-Dec)",
  unit: "rupees",
  labels: ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"],
  values: [12129155.12, 16659870.89, 7553526.3, 8802406.69, 8308708.61, 12950024.51, 10392632.07, 8339136.02, 1256124.81],
  source: "v_sales_vouchers, FY 2026-27, grouped by month",
};

function chatResult(answer: string, charts: unknown[], speechText: string | null = null) {
  return {
    answer,
    status: "ok",
    tool_calls: [
      { tool_name: "run_analytics_sql", status: "executed", duration_ms: 120 },
      { tool_name: "render_chart", status: "executed", duration_ms: 2 },
    ],
    model: "claude-sonnet-5",
    input_tokens: 45980,
    output_tokens: 9127,
    duration_ms: 96400,
    request_id: "e2e-analysis",
    ui_actions: [],
    charts,
    active_context: null,
    speech_text: speechText,
    error_category: null,
    error_label: null,
    error_detail: null,
    retryable: null,
  };
}

// The Command Center refuses to render anything at all until its own
// daily-summary query resolves (see that page's `summary.isError` early
// return), and the chat panel lives below that gate. Every field the UI
// reads off this shape is optional by design (types/daily-summary.ts),
// so a structurally valid minimum is enough — nothing in this stub is
// asserted on, it exists only to get past the gate to the panel under
// test.
const DAILY_SUMMARY_STUB = (() => {
  const agent = (summary: string) => ({
    status: "success",
    summary,
    data: {},
    findings: [],
    recommendations: [],
    risk_level: "low",
    errors: [],
  });
  return {
    generated_at: "2026-12-13T10:00:00+05:30",
    role: "md",
    sales: {
      ...agent("Sales steady."),
      most_recent_day: {
        data_quality: "real",
        date: "2026-12-09",
        is_today: false,
        revenue: 1256124.81,
        transaction_count: 4,
        freshness_warning: null,
        note: null,
      },
    },
    outstanding: { ...agent("Receivables stable."), data: {} },
    stock: { ...agent("Stock stable."), data: {}, stock_value_sqlite_freshness_warning: null },
    risks: agent("No critical risks."),
    automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 0, failed_workflows: 0 },
    briefing: { generated_by: "deterministic", sections: { sales: [], outstanding: [], stock: [], risks: [], actions: [] } },
    recommendation_feed: [],
    data_authority_note: "Stubbed for the UI test — see this spec's own header.",
  };
})();

async function stubSession(page: Page) {
  // The AuthGuard bootstraps the in-memory session from this one call.
  await page.route("**/api/auth/refresh", (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        accessToken: "e2e-stub-token",
        user: { username: "e2e_md", role: "md", name: "E2E Reviewer" },
      }),
    })
  );
  await page.route("**/api/agent-core-test/daily-summary", (route: Route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(DAILY_SUMMARY_STUB) })
  );
}

// Deliberately NOT stubbing every other dashboard API. Those calls 401
// without a real cookie, each surrounding panel renders its own honest
// empty/error state, and the panel under test is unaffected — which is
// closer to what a reviewer looking at the screenshot should see than a
// page full of invented figures would be.

test.beforeAll(() => {
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
});

test.describe("PermaBot analyst mode in the real UI", () => {
  test("a typed analysis question renders the full answer and its chart", async ({ page }, testInfo) => {
    await stubSession(page);
    await page.route("**/api/ai/chat", (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(chatResult(LIVE_ANSWER, [LIVE_CHART])),
      })
    );

    await page.goto("/command-center");

    const input = page.getByPlaceholder("e.g. Show me outstanding and recent sales for Steer Engineering");
    await expect(input).toBeVisible({ timeout: 15_000 });
    await input.fill("Why did sales drop compared to last year and how can we increase it?");
    await input.press("Enter");

    // The answer text — markdown rendered, not literal pipes.
    await expect(page.getByText("Sales did not drop this year", { exact: false })).toBeVisible({ timeout: 15_000 });
    await expect(page.locator("table").first()).toBeVisible();
    await expect(page.getByText("₹8,63,91,585")).toBeVisible();
    await expect(page.getByText("Suggestions", { exact: false }).first()).toBeVisible();
    // The literal failure the markdown renderer exists to prevent.
    await expect(page.getByText("|---|---|")).toHaveCount(0);

    // The chart — a real <svg> with real bars, which is the thing jsdom
    // cannot produce and this spec exists for.
    const figure = page.locator("figure").first();
    await expect(figure).toBeVisible();
    await expect(figure.getByText(LIVE_CHART.title)).toBeVisible();
    await expect(figure.locator("svg .recharts-bar-rectangle")).toHaveCount(LIVE_CHART.values.length);
    // Indian number formatting on the axis (lakh/crore-compact), never
    // a raw 4812783.99 or a US-grouped 4,812,783.
    await expect(figure.locator("svg")).toContainText(/₹[\d.]+(Cr|L)/);
    // The source line, so a figure on screen can be traced to a query.
    await expect(figure.getByText(LIVE_CHART.source!)).toBeVisible();

    await page.locator("figure").first().scrollIntoViewIfNeeded();
    await page.screenshot({
      path: `${SCREENSHOT_DIR}/text-analysis-${testInfo.project.name}.png`,
      fullPage: true,
    });
  });

  test("a voice transcript takes the same pipeline and renders the same way", async ({ page }, testInfo) => {
    await stubSession(page);

    const speech =
      "इस साल sales 8.3 प्रतिशत बढ़ी है, घटी नहीं — लगभग 8 करोड़ 64 लाख रुपये। पूरी detail screen पर है।";

    // The voice path tries the SSE endpoint first and falls back to the
    // plain one; both are stubbed so whichever it reaches, the turn
    // completes with the same result.
    await page.route("**/api/ai/chat/stream", (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body:
          `data: ${JSON.stringify({ type: "display_delta", text: "Month-wise sales trend…" })}\n\n` +
          `data: ${JSON.stringify({ type: "done", ...chatResult(LIVE_ANSWER, [LIVE_TREND_CHART], speech) })}\n\n`,
      })
    );
    await page.route("**/api/ai/chat", (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(chatResult(LIVE_ANSWER, [LIVE_TREND_CHART], speech)),
      })
    );

    await page.goto("/dashboard");

    // Open the globally-mounted voice dock.
    await page.getByRole("button", { name: /Ask Permaweld — voice command/ }).click();

    // The dock's typed bridge runs through the EXACT SAME
    // handleTranscript() pipeline a spoken transcript does — including
    // matchIntent() and the new question-shape routing that is the whole
    // subject of the voice bug fix. So typing the transcript here
    // exercises the real voice path without needing the Web Speech API,
    // which headless Chromium does not provide.
    const voiceInput = page.getByLabel("Message Permaweld AI");
    await expect(voiceInput).toBeVisible({ timeout: 15_000 });
    // A transcript that CONTAINS the bare "sales" trigger — before the
    // fix this matched the Sales navigation intent and answered
    // "Opening Sales…" instead of ever reaching PermaBot.
    await voiceInput.fill("why did sales drop compared to last year");
    await voiceInput.press("Enter");

    // It was answered, not navigated: still on /dashboard, and the real
    // analysis answer is on screen.
    await expect(page.getByText("Sales did not drop this year", { exact: false })).toBeVisible({ timeout: 20_000 });
    expect(new URL(page.url()).pathname).toBe("/dashboard");
    await expect(page.getByText("✅ Opening Sales...")).toHaveCount(0);

    // The full answer is shown even though the spoken half is short.
    await expect(page.locator("table").first()).toBeVisible();
    await expect(page.locator("figure").first()).toBeVisible();
    // The spoken half is for the TTS engine, never rendered on screen.
    await expect(page.getByText("पूरी detail screen पर है")).toHaveCount(0);

    await page.screenshot({
      path: `${SCREENSHOT_DIR}/voice-analysis-${testInfo.project.name}.png`,
      fullPage: true,
    });
  });
});
