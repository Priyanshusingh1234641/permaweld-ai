// PermaBot upgrade Phase 1, 2026-12-14 — end-to-end check of the two
// Phase 1 things that are visible on screen: the provenance line under
// every answer, and a Customer 360 answer with its sales-trend chart.
//
// WHICH APP THIS RUNS AGAINST. Not the live one. The live `next start`
// serves a pre-built `.next/`, so Phase 1's UI is invisible to it until
// it is rebuilt and restarted — and staff are online, so a restart is not
// allowed and rebuilding `.next/` underneath the running server would
// break the live app for them anyway. So this runs against a SECOND
// instance built into its own directory and served on another port,
// exactly as the project CLAUDE.md's live-test rule prescribes:
//
//   NEXT_DIST_DIR=.next-e2e npm run build
//   NEXT_DIST_DIR=.next-e2e npx next start -p 3100
//   PERMABOT_E2E_BASE_URL=http://localhost:3100 npx playwright test e2e/permabot-phase1.spec.ts
//
// One side effect to undo afterwards: that build rewrites
// next-app/tsconfig.json, adding `.next-e2e/types` includes and
// reformatting the file. Those are local build artifacts of the throwaway
// instance — `git checkout -- next-app/tsconfig.json` after the run, and
// never commit them.
//
// WHAT IS STUBBED, AND WHAT THAT DOES AND DOES NOT PROVE. Same two
// responses the analyst spec stubs and for the same reasons: POST
// /api/auth/refresh (no credential available, and CLAUDE.md forbids
// printing a plaintext test password) and POST /api/ai/chat
// (determinism, and no real Claude call billed per run). So this tests
// the RENDERING contract and not the browser->Express->FastAPI
// transport. The backend half is covered hermetically by
// tests/test_permabot_phase1.py and was additionally exercised against
// the real analytics store (see reference/PERMABOT_UPGRADE_PLAN.md).
//
// The stubbed provenance block and chart below are the REAL ones: the
// provenance shape is what agent_core/llm/provenance.py actually
// produces for a two-tool turn, and the chart is the shape
// agent_core/llm/customer_overview.py composes. Figures are rounded,
// invented stand-ins — this file is committed to reference-adjacent
// source, so it carries no real customer's name or amounts (see
// CLAUDE.md's rule on where real figures may live).
import { expect, test, type Page, type Route } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

// private_docs/ is gitignored — a screenshot of a real answer shows real
// customer names and amounts, so it must never land in reference/.
const SCREENSHOT_DIR = resolve(__dirname, "../../private_docs/screenshots/permabot_phase1");

const PROVENANCE = {
  sources: [
    {
      source: "analytics_store",
      label: "Tally (synced accounts data)",
      tools: ["get_customer_overview"],
      data_as_of: "2026-11-25",
    },
  ],
  data_as_of: "2026-11-25",
  as_of_conflict: false,
  tool_count: 1,
};

// Two sources whose as-of dates genuinely differ — the case the
// provenance line has to report honestly rather than silently taking the
// newest date.
const CONFLICTING_PROVENANCE = {
  sources: [
    { source: "tally_store", label: "Tally (synced accounts data)", tools: ["get_sales_intelligence"], data_as_of: "2025-07-23" },
    { source: "live_excel", label: "Stock sheet (live Excel)", tools: ["get_inventory_intelligence"], data_as_of: "2026-12-14" },
  ],
  data_as_of: "2025-07-23",
  as_of_conflict: true,
  tool_count: 2,
};

const CUSTOMER_360_ANSWER = `## Northern Alloys — the full picture

Lifetime sales are ₹1,59,25,886 across 30 invoices, and they last ordered on 25 November 2026.

| Fiscal year | Sales | Invoices |
|---|---|---|
| 2024-25 | ₹53,76,120 | 10 |
| 2025-26 | ₹54,25,140 | 11 |
| 2026-27 | ₹51,24,626 | 9 |

The 2026-27 figure is **not** a decline — that year is still in progress.

**Outstanding**

₹9,73,260 across 2 bills, all of it in the 0-30 day bucket. Nothing is genuinely overdue.

**What they buy**

OMEGA 85 5KG is the bulk of it at ₹1,15,80,908, with OMEGA 77 5KG a distant second at ₹17,01,812.

How calculated: v_sales_vouchers, v_outstanding_bills, v_sales_lines, all years, this site only`;

const TREND_CHART = {
  chart_type: "line",
  title: "Monthly sales — Northern Alloys",
  unit: "rupees",
  labels: ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"],
  values: [412000, 1094869, 388000, 515000, 1216574, 973260],
  source: "v_sales_vouchers",
};

function chatResult(answer: string, charts: unknown[], provenance: unknown) {
  return {
    answer,
    status: "ok",
    tool_calls: [{ tool_name: "get_customer_overview", status: "executed", duration_ms: 240 }],
    model: "claude-sonnet-5",
    input_tokens: 12000,
    output_tokens: 1800,
    duration_ms: 8400,
    request_id: "e2e-phase1",
    ui_actions: [],
    charts,
    provenance,
    active_context: null,
    speech_text: null,
    error_category: null,
    error_label: null,
    error_detail: null,
    retryable: null,
  };
}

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
    generated_at: "2026-12-14T09:00:00+05:30",
    role: "md",
    sales: {
      ...agent("Sales steady."),
      most_recent_day: {
        data_quality: "real",
        date: "2026-11-25",
        is_today: false,
        revenue: 486630,
        transaction_count: 2,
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

const CHAT_PLACEHOLDER = "e.g. Show me outstanding and recent sales for Steer Engineering";

async function ask(page: Page, question: string) {
  await page.goto("/command-center");
  const input = page.getByPlaceholder(CHAT_PLACEHOLDER);
  await expect(input).toBeVisible({ timeout: 20_000 });
  await input.fill(question);
  await input.press("Enter");
}

// Resolves once the line curve's own geometry has stopped changing for
// two consecutive animation frames — i.e. recharts has finished drawing.
// Polls the real path rather than sleeping a fixed time, so it is neither
// flaky on a slow machine nor needlessly slow on a fast one.
async function waitForChartAnimation(page: Page) {
  const curve = page.locator("svg .recharts-line-curve").first();
  if ((await curve.count()) === 0) return;
  let previous = "";
  for (let i = 0; i < 40; i += 1) {
    const current = (await curve.getAttribute("stroke-dasharray")) ?? "none";
    const d = (await curve.getAttribute("d")) ?? "";
    const signature = `${current}|${d.length}`;
    if (signature === previous) return;
    previous = signature;
    await page.waitForTimeout(100);
  }
}

test.beforeAll(() => {
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
});

test.describe("PermaBot Phase 1 in the real UI", () => {
  test("a Customer 360 answer shows its source, data date and trend chart", async ({ page }, testInfo) => {
    await stubSession(page);
    await page.route("**/api/ai/chat", (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(chatResult(CUSTOMER_360_ANSWER, [TREND_CHART], PROVENANCE)),
      })
    );

    await ask(page, "Tell me everything about Northern Alloys");

    // The answer itself, markdown rendered rather than literal.
    await expect(page.getByText("the full picture", { exact: false })).toBeVisible({ timeout: 20_000 });
    await expect(page.locator("table").first()).toBeVisible();
    await expect(page.getByText("₹1,59,25,886")).toBeVisible();
    await expect(page.getByText("|---|---|")).toHaveCount(0);

    // THE PHASE 1 GUARANTEE: source and data date, under the answer, as
    // their own element rather than words the model had to remember.
    await expect(page.getByText("Source:", { exact: false })).toBeVisible();
    await expect(page.getByText("Tally (synced accounts data)", { exact: false })).toBeVisible();
    await expect(page.getByText("Data up to 25 Nov 2026")).toBeVisible();
    // Never today's date when the data runs to an earlier one.
    await expect(page.getByText("Data up to 14 Dec 2026")).toHaveCount(0);

    // The sales trend chart — a real <svg>, the thing jsdom cannot render.
    const figure = page.locator("figure").first();
    await expect(figure).toBeVisible();
    await expect(figure.getByText(TREND_CHART.title)).toBeVisible();
    await expect(figure.locator("svg .recharts-line")).toHaveCount(1);
    await expect(figure.locator("svg")).toContainText(/₹[\d.]+(Cr|L)/);

    await figure.scrollIntoViewIfNeeded();
    // Recharts animates a line by growing its stroke dash over ~1.5s, and
    // the dots appear immediately. Screenshotting before that settles
    // captures a line that stops partway with bare dots after it, which
    // reads as a rendering bug when nothing is wrong. Wait for the curve
    // to stop animating rather than lowering the real animation (the
    // animation is a deliberate product choice, not a test artifact).
    await waitForChartAnimation(page);
    await page.screenshot({
      path: `${SCREENSHOT_DIR}/customer-360-${testInfo.project.name}.png`,
      fullPage: true,
    });
  });

  test("disagreeing sources are reported honestly, not flattened to the newest", async ({ page }, testInfo) => {
    await stubSession(page);
    await page.route("**/api/ai/chat", (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(
          chatResult("Stock is steady and sales are up on last year.", [], CONFLICTING_PROVENANCE)
        ),
      })
    );

    await ask(page, "How is stock looking against sales?");

    await expect(page.getByText("Stock is steady", { exact: false })).toBeVisible({ timeout: 20_000 });
    // The headline date is the OLDEST — an answer is only as current as
    // its oldest input.
    await expect(page.getByText("Data up to 23 Jul 2025")).toBeVisible();
    await expect(page.getByText("sources differ, showing the oldest", { exact: false })).toBeVisible();
    // And the per-source breakdown is shown so the reader can see which
    // half is stale.
    await expect(page.getByText("Stock sheet (live Excel): 14 Dec 2026", { exact: false })).toBeVisible();

    await page.screenshot({
      path: `${SCREENSHOT_DIR}/provenance-conflict-${testInfo.project.name}.png`,
      fullPage: true,
    });
  });

  test("an answer with no tool behind it makes no source claim at all", async ({ page }) => {
    await stubSession(page);
    await page.route("**/api/ai/chat", (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...chatResult("Hello — ask me anything about the business.", [], null),
          tool_calls: [],
        }),
      })
    );

    await ask(page, "hello");

    await expect(page.getByText("ask me anything", { exact: false })).toBeVisible({ timeout: 20_000 });
    // A greeting has no data behind it. "Source not recorded" on a
    // greeting would be noise, not honesty.
    await expect(page.getByText("Source:", { exact: false })).toHaveCount(0);
    await expect(page.getByText("Data up to", { exact: false })).toHaveCount(0);
  });
});
