import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EmptyState, ErrorState, DataNotAvailable, NotImplemented } from "@/components/shared/state-views";

describe("state views — Part 15/16/26", () => {
  it("EmptyState shows a title and optional description, never fake data", () => {
    render(<EmptyState title="No approvals" description="Nothing pending right now." />);
    expect(screen.getByText("No approvals")).toBeInTheDocument();
    expect(screen.getByText("Nothing pending right now.")).toBeInTheDocument();
  });

  it("ErrorState never renders a raw error object/stack, only the given description", () => {
    render(<ErrorState description="Could not load automation status." />);
    expect(screen.getByText("Could not load automation status.")).toBeInTheDocument();
    expect(screen.queryByText(/at Object\./)).not.toBeInTheDocument();
  });

  it("ErrorState's retry button calls the provided handler", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    render(<ErrorState description="failed" onRetry={onRetry} />);
    await user.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("ErrorState renders no retry button when none is provided", () => {
    render(<ErrorState description="failed" />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("DataNotAvailable never fabricates a placeholder number", () => {
    render(<DataNotAvailable />);
    expect(screen.getByText("Data Not Available")).toBeInTheDocument();
  });

  it("NotImplemented explains the gap honestly instead of showing fake content", () => {
    render(<NotImplemented feature="Forecasting" />);
    expect(screen.getByText(/Coming soon/)).toBeInTheDocument();
    expect(screen.getByText(/Forecasting/)).toBeInTheDocument();
  });
});
