import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { PeriodSelector } from "@/components/shared/period-selector";
import { usePeriodStore } from "@/stores/period-store";

describe("PeriodSelector", () => {
  beforeEach(() => {
    window.localStorage.removeItem("permaweld-period-store-v1");
    usePeriodStore.setState({ quickPick: "this_fy", customRange: null });
  });

  afterEach(() => {
    window.localStorage.removeItem("permaweld-period-store-v1");
  });

  it("reflects the store's current quick pick", () => {
    render(<PeriodSelector />);
    expect(screen.getByText("This FY")).toBeInTheDocument();
  });

  it("only shows the custom date inputs when 'Custom' is selected", () => {
    render(<PeriodSelector />);
    expect(screen.queryByLabelText("Custom period start date")).not.toBeInTheDocument();

    usePeriodStore.getState().setQuickPick("custom");
    render(<PeriodSelector />);
    expect(screen.getAllByLabelText("Custom period start date").length).toBeGreaterThan(0);
  });

  it("filling in both custom dates commits a custom range to the shared store", async () => {
    usePeriodStore.getState().setQuickPick("custom");
    render(<PeriodSelector />);

    const from = screen.getAllByLabelText("Custom period start date")[0];
    const to = screen.getAllByLabelText("Custom period end date")[0];
    fireEvent.change(from, { target: { value: "2026-06-01" } });
    fireEvent.change(to, { target: { value: "2026-06-15" } });

    await waitFor(() => {
      expect(usePeriodStore.getState().customRange).toEqual({ from: "2026-06-01", to: "2026-06-15" });
    });
  });
});
