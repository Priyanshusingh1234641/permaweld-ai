import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DiscrepancyNotice, hasDataSourceDiscrepancy } from "@/components/shared/discrepancy-warning";

describe("hasDataSourceDiscrepancy", () => {
  it("detects the exact phrase MultiAgentOrchestrator attaches to context.reason", () => {
    expect(
      hasDataSourceDiscrepancy(
        "Overall risk: critical. 1 data-source warning(s) attached — see insight.warnings."
      )
    ).toBe(true);
  });

  it("is case-insensitive", () => {
    expect(hasDataSourceDiscrepancy("1 DATA-SOURCE WARNING(s) attached")).toBe(true);
  });

  it("returns false for an ordinary reason with no discrepancy", () => {
    expect(hasDataSourceDiscrepancy("Overall risk: high. Correlated finding(s): liquidity_risk")).toBe(false);
  });
});

describe("DiscrepancyNotice", () => {
  it("names the authoritative source and never fabricates the two figures", () => {
    render(<DiscrepancyNotice />);
    expect(screen.getByText(/DATA SOURCE DISCREPANCY FLAGGED/)).toBeInTheDocument();
    expect(screen.getByText(/smart_accounts.py/)).toBeInTheDocument();
    // Must not render a rupee amount it was never given.
    expect(screen.queryByText(/₹/)).not.toBeInTheDocument();
  });
});
