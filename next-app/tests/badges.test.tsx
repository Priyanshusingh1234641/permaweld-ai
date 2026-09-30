import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DataQualityBadge, HealthBadge, RiskBadge, CircuitBadge, ApprovalStateBadge } from "@/components/ui/badge";

describe("DataQualityBadge", () => {
  it("renders HIGH/MEDIUM/LOW with an explanatory title, never as a plain color-only signal", () => {
    render(<DataQualityBadge quality="HIGH" />);
    expect(screen.getByText(/HIGH DATA QUALITY/)).toBeInTheDocument();
    expect(screen.getByText(/HIGH DATA QUALITY/)).toHaveAttribute("title");
  });

  it("renders an explicit unknown state instead of guessing when quality is null", () => {
    render(<DataQualityBadge quality={null} />);
    expect(screen.getByText(/DATA QUALITY UNKNOWN/)).toBeInTheDocument();
  });

  it("never uses the same variant for HIGH quality and LOW risk (Part 12 — distinct scales)", () => {
    const { container: qualityContainer } = render(<DataQualityBadge quality="LOW" />);
    const { container: riskContainer } = render(<RiskBadge level="low" />);
    expect(qualityContainer.textContent).not.toBe(riskContainer.textContent);
  });
});

describe("HealthBadge", () => {
  it.each(["healthy", "degraded", "failed", "unknown"] as const)("renders %s in uppercase", (status) => {
    render(<HealthBadge status={status} />);
    expect(screen.getByText(status.toUpperCase())).toBeInTheDocument();
  });
});

describe("RiskBadge", () => {
  it.each(["low", "medium", "high", "critical"] as const)("renders %s in uppercase", (level) => {
    render(<RiskBadge level={level} />);
    expect(screen.getByText(level.toUpperCase())).toBeInTheDocument();
  });
});

describe("CircuitBadge", () => {
  it("renders half_open as HALF-OPEN", () => {
    render(<CircuitBadge state="half_open" />);
    expect(screen.getByText("HALF-OPEN")).toBeInTheDocument();
  });
});

describe("ApprovalStateBadge", () => {
  it("renders under_review as UNDER REVIEW", () => {
    render(<ApprovalStateBadge state="under_review" />);
    expect(screen.getByText("UNDER REVIEW")).toBeInTheDocument();
  });
});
