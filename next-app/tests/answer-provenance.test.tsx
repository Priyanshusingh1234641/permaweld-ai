// PermaBot upgrade Phase 1, 2026-12-14 — the "source + data up to <date>"
// line under every answer.
//
// The backend guarantee is tested in tests/test_permabot_phase1.py; these
// cover the half that decides what the user actually sees, including the
// two ways a date can go wrong on screen (a timezone shifting it by a day,
// and a missing date being rendered as today's).
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { AnswerProvenanceLine, formatAsOfDate } from "@/components/chat/answer-provenance";
import { AnswerBody } from "@/components/chat/answer-body";
import type { AnswerProvenance } from "@/types/ai-chat";

const tally = (dataAsOf: string | null): AnswerProvenance => ({
  sources: [{ source: "tally_store", label: "Tally (synced accounts data)", tools: ["query_metric"], data_as_of: dataAsOf }],
  data_as_of: dataAsOf,
  as_of_conflict: false,
  tool_count: 1,
});

describe("formatAsOfDate", () => {
  it("renders an ISO date in plain Indian-business style", () => {
    expect(formatAsOfDate("2026-11-25")).toBe("25 Nov 2026");
    expect(formatAsOfDate("2025-07-23")).toBe("23 Jul 2025");
  });

  it("does not shift the date by a day for a viewer behind UTC", () => {
    // new Date("2026-01-01") is UTC midnight, which is 31 Dec for anyone
    // west of Greenwich. The ISO string is split, not Date-parsed, so
    // the day is whatever the backend said it was.
    expect(formatAsOfDate("2026-01-01")).toBe("1 Jan 2026");
    expect(formatAsOfDate("2026-12-31")).toBe("31 Dec 2026");
  });

  it("shows an unexpected value rather than inventing a date for it", () => {
    expect(formatAsOfDate("not a date")).toBe("not a date");
    expect(formatAsOfDate("2026-13-01")).toBe("2026-13-01");
  });
});

describe("AnswerProvenanceLine", () => {
  it("shows the source and the data date", () => {
    render(<AnswerProvenanceLine provenance={tally("2026-11-25")} />);
    expect(screen.getByText(/Tally \(synced accounts data\)/)).toBeInTheDocument();
    expect(screen.getByText(/Data up to 25 Nov 2026/)).toBeInTheDocument();
  });

  it("says the date was not reported rather than showing today's", () => {
    render(<AnswerProvenanceLine provenance={tally(null)} />);
    expect(screen.getByText(/Data date not reported/)).toBeInTheDocument();
    expect(screen.queryByText(/Data up to/)).not.toBeInTheDocument();
  });

  it("renders nothing at all for a turn that called no tool", () => {
    // A greeting has no data behind it, so it makes no source claim —
    // "source not recorded" on a greeting would be noise, not honesty.
    const { container } = render(<AnswerProvenanceLine provenance={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when the sources list is empty", () => {
    const { container } = render(
      <AnswerProvenanceLine provenance={{ sources: [], data_as_of: "2026-11-25", as_of_conflict: false, tool_count: 0 }} />
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("names every distinct source once", () => {
    render(
      <AnswerProvenanceLine
        provenance={{
          sources: [
            { source: "tally_store", label: "Tally (synced accounts data)", tools: ["get_sales_intelligence"], data_as_of: "2026-11-25" },
            { source: "app_store", label: "This app's own records", tools: ["get_quotation_by_reference"], data_as_of: null },
          ],
          data_as_of: "2026-11-25",
          as_of_conflict: false,
          tool_count: 2,
        }}
      />
    );
    expect(screen.getByText(/Tally \(synced accounts data\) · This app's own records/)).toBeInTheDocument();
  });

  it("warns and breaks down the dates when sources disagree", () => {
    render(
      <AnswerProvenanceLine
        provenance={{
          sources: [
            { source: "tally_store", label: "Tally (synced accounts data)", tools: ["get_sales_intelligence"], data_as_of: "2025-07-23" },
            { source: "live_excel", label: "Stock sheet (live Excel)", tools: ["get_inventory_intelligence"], data_as_of: "2026-12-14" },
          ],
          data_as_of: "2025-07-23",
          as_of_conflict: true,
          tool_count: 2,
        }}
      />
    );
    // The headline is the OLDEST date — an answer is only as current as
    // its oldest input.
    expect(screen.getByText(/Data up to 23 Jul 2025/)).toBeInTheDocument();
    expect(screen.getByText(/sources differ, showing the oldest/)).toBeInTheDocument();
    // And each source's own date is listed so the breakdown is visible.
    expect(screen.getByText(/Stock sheet \(live Excel\): 14 Dec 2026/)).toBeInTheDocument();
  });

  it("does not list the per-source breakdown when there is no conflict", () => {
    render(<AnswerProvenanceLine provenance={tally("2026-11-25")} />);
    expect(screen.queryByText(/sources differ/)).not.toBeInTheDocument();
  });
});

describe("AnswerBody mounts the provenance line", () => {
  it("shows the source under a real answer", () => {
    render(<AnswerBody text="Total sales were ₹8,63,91,585." provenance={tally("2026-11-25")} />);
    expect(screen.getByText(/Total sales were/)).toBeInTheDocument();
    expect(screen.getByText(/Data up to 25 Nov 2026/)).toBeInTheDocument();
  });

  it("renders an answer unchanged when no provenance is passed", () => {
    // Every pre-Phase-1 caller passes only `text`; none of them may break.
    render(<AnswerBody text="Hello." />);
    expect(screen.getByText("Hello.")).toBeInTheDocument();
    expect(screen.queryByText(/Source:/)).not.toBeInTheDocument();
  });
});
