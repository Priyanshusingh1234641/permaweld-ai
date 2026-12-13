import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import {
  MAX_PIE_POINTS,
  MAX_POINTS,
  parseChartSpec,
  parseChartSpecs,
  type ChartSpec,
} from "@/lib/charts/chart-spec";
import { AnswerCharts } from "@/components/chat/answer-chart";

// PermaBot analyst mode, 2026-12-13 — the FRONTEND's own gate on a chart
// spec, plus the rendering contract.
//
// The limits asserted here must stay equal to agent_core/llm/charts.py's
// (MAX_POINTS / MAX_PIE_POINTS / the type and unit sets). The Python
// side has its own copy of these tests; if one side's limits move and the
// other's do not, one gate starts refusing what the other allows.

function spec(overrides: Record<string, unknown> = {}) {
  return {
    chart_type: "bar",
    title: "Sales by month, FY 2026-27",
    unit: "rupees",
    labels: ["2026-04", "2026-05", "2026-06"],
    values: [1000000, 1250000.5, 980000],
    ...overrides,
  };
}

describe("parseChartSpec accepts a well-formed spec", () => {
  it("returns the spec with its figures untouched", () => {
    const parsed = parseChartSpec(spec({ source: "v_sales_vouchers, by month" }));
    expect(parsed).not.toBeNull();
    expect(parsed!.chart_type).toBe("bar");
    // Exactness matters: a chart of real rupee figures must never be
    // silently rounded on the way to the renderer.
    expect(parsed!.values).toEqual([1000000, 1250000.5, 980000]);
    expect(parsed!.source).toBe("v_sales_vouchers, by month");
  });

  it("accepts every documented chart type and unit", () => {
    for (const chart_type of ["bar", "line", "pie"]) {
      expect(parseChartSpec(spec({ chart_type }))).not.toBeNull();
    }
    for (const unit of ["rupees", "quantity", "count", "percent", "days"]) {
      expect(parseChartSpec(spec({ unit }))).not.toBeNull();
    }
  });
});

describe("parseChartSpec refuses anything malformed", () => {
  const badSpecs: [string, Record<string, unknown>][] = [
    ["an unknown chart type", { chart_type: "scatter" }],
    ["markup as a chart type", { chart_type: "<script>" }],
    ["a free-form unit", { unit: "rupees per kg" }],
    ["an empty title", { title: "" }],
    ["a whitespace title", { title: "   " }],
    ["an over-long title", { title: "x".repeat(200) }],
    ["mismatched label/value lengths", { labels: ["a", "b"], values: [1] }],
    ["no points at all", { labels: [], values: [] }],
    ["a string value", { values: ["1000000", 2, 3] }],
    ["a NaN value", { values: [Number.NaN, 2, 3] }],
    ["an Infinity value", { values: [Number.POSITIVE_INFINITY, 2, 3] }],
    ["a null label", { labels: [null, "b", "c"] }],
    ["an over-long label", { labels: ["x".repeat(100), "b", "c"] }],
    ["a negative pie slice", { chart_type: "pie", labels: ["a", "b"], values: [-1, 5] }],
    ["a zero-summing pie", { chart_type: "pie", labels: ["a", "b"], values: [0, 0] }],
  ];

  it.each(badSpecs)("refuses %s", (_label, overrides) => {
    expect(parseChartSpec(spec(overrides))).toBeNull();
  });

  it("refuses non-objects outright", () => {
    for (const candidate of [null, undefined, "bar", 42, ["bar"], true]) {
      expect(parseChartSpec(candidate)).toBeNull();
    }
  });
});

describe("point limits match the backend's", () => {
  const labels = (n: number) => Array.from({ length: n }, (_, i) => `L${i}`);
  const values = (n: number) => Array.from({ length: n }, (_, i) => i + 1);

  it("allows exactly MAX_POINTS and refuses one more", () => {
    expect(parseChartSpec(spec({ labels: labels(MAX_POINTS), values: values(MAX_POINTS) }))).not.toBeNull();
    expect(parseChartSpec(spec({ labels: labels(MAX_POINTS + 1), values: values(MAX_POINTS + 1) }))).toBeNull();
  });

  it("holds a pie to the tighter MAX_PIE_POINTS", () => {
    const over = { chart_type: "pie", labels: labels(MAX_PIE_POINTS + 1), values: values(MAX_PIE_POINTS + 1) };
    expect(parseChartSpec(spec(over))).toBeNull();
    const at = { chart_type: "pie", labels: labels(MAX_PIE_POINTS), values: values(MAX_PIE_POINTS) };
    expect(parseChartSpec(spec(at))).not.toBeNull();
  });
});

describe("parseChartSpecs filters a response's charts array", () => {
  it("keeps the valid ones and drops the rest", () => {
    const parsed = parseChartSpecs([spec(), spec({ chart_type: "nonsense" }), spec({ chart_type: "line" }), "junk"]);
    expect(parsed.map((p) => p.chart_type)).toEqual(["bar", "line"]);
  });

  it("returns [] for a missing or non-array value", () => {
    expect(parseChartSpecs(undefined)).toEqual([]);
    expect(parseChartSpecs(null)).toEqual([]);
    expect(parseChartSpecs({})).toEqual([]);
  });
});

// Rendering. recharts measures its container, which jsdom reports as 0x0,
// so the SVG marks themselves are not assertable here — what IS
// assertable, and what actually matters, is that a valid spec produces a
// titled figure and an invalid one produces nothing at all.
describe("AnswerCharts rendering", () => {
  it("renders a figure with the spec's title and source", () => {
    render(<AnswerCharts charts={[spec({ source: "v_sales_vouchers, FY 2026-27, grouped by month" })]} />);
    expect(screen.getByText("Sales by month, FY 2026-27")).toBeTruthy();
    expect(screen.getByText("v_sales_vouchers, FY 2026-27, grouped by month")).toBeTruthy();
  });

  it("renders nothing for an invalid spec — the answer text still has the figures", () => {
    const { container } = render(<AnswerCharts charts={[spec({ chart_type: "scatter" })]} />);
    expect(container.querySelector("figure")).toBeNull();
  });

  it("renders nothing when a turn has no charts", () => {
    for (const charts of [undefined, null, [], "nope"]) {
      const { container } = render(<AnswerCharts charts={charts} />);
      expect(container.querySelector("figure")).toBeNull();
    }
  });

  it("renders every valid chart on a turn, and skips the invalid ones", () => {
    const { container } = render(
      <AnswerCharts
        charts={[
          spec({ title: "First chart" }),
          spec({ title: "Broken chart", values: ["x", "y", "z"] }),
          spec({ title: "Second chart", chart_type: "line" }),
        ]}
      />
    );
    expect(container.querySelectorAll("figure")).toHaveLength(2);
    expect(screen.getByText("First chart")).toBeTruthy();
    expect(screen.getByText("Second chart")).toBeTruthy();
    expect(screen.queryByText("Broken chart")).toBeNull();
  });

  it("shows real customer names — the spec arrives already unmasked", () => {
    // Masking is a Claude-facing boundary only: agent_core/llm/client.py
    // unmasks the spec's labels before it leaves the server, so a token
    // must never be what the user reads. See the Python side's
    // test_chart_labels_are_unmasked_for_display.
    render(
      <AnswerCharts
        charts={[
          spec({
            title: "Top customers, FY 2026-27",
            labels: ["HINDALCO INDUSTRIES LTD.", "BEML LTD - KGF"],
            values: [5124626, 546159],
          }),
        ]}
      />
    );
    expect(screen.getByText("Top customers, FY 2026-27")).toBeTruthy();
    expect(screen.queryByText(/CUST_/)).toBeNull();
  });
});

// A typed spec must satisfy the exported interface — a compile-time check
// that the parse result is usable without further narrowing.
describe("types", () => {
  it("parses into a usable ChartSpec", () => {
    const parsed: ChartSpec | null = parseChartSpec(spec());
    expect(parsed?.labels.length).toBe(3);
  });
});
