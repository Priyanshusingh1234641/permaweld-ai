import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";
import * as freshnessApi from "@/lib/api/freshness";

describe("DataFreshnessBadge", () => {
  it('shows "Up to date" for a fresh sync, with the company name', async () => {
    vi.spyOn(freshnessApi, "getTallyFreshness").mockResolvedValue({
      last_successful_sync_at: "2026-12-04T08:00:00+00:00",
      hours_since_last_successful_sync: 2.0,
      status: "fresh",
      company: "Permaweld Private Limited 2026-27",
    });
    renderWithQueryClient(<DataFreshnessBadge />);
    await waitFor(() => expect(screen.getByText("Up to date")).toBeInTheDocument());
    expect(screen.getByText(/Permaweld Private Limited 2026-27/)).toBeInTheDocument();
  });

  it('shows "Stale" for an amber status', async () => {
    vi.spyOn(freshnessApi, "getTallyFreshness").mockResolvedValue({
      last_successful_sync_at: "2026-12-03T00:00:00+00:00",
      hours_since_last_successful_sync: 30,
      status: "amber",
      company: null,
    });
    renderWithQueryClient(<DataFreshnessBadge />);
    await waitFor(() => expect(screen.getByText("Stale")).toBeInTheDocument());
  });

  it('shows "Very stale" for a red status', async () => {
    vi.spyOn(freshnessApi, "getTallyFreshness").mockResolvedValue({
      last_successful_sync_at: "2026-11-20T00:00:00+00:00",
      hours_since_last_successful_sync: 400,
      status: "red",
      company: null,
    });
    renderWithQueryClient(<DataFreshnessBadge />);
    await waitFor(() => expect(screen.getByText("Very stale")).toBeInTheDocument());
  });

  it('shows "Never synced" and "Never" rather than a fabricated date when nothing has ever succeeded', async () => {
    vi.spyOn(freshnessApi, "getTallyFreshness").mockResolvedValue({
      last_successful_sync_at: null,
      hours_since_last_successful_sync: null,
      status: "never_synced",
      company: null,
    });
    renderWithQueryClient(<DataFreshnessBadge />);
    await waitFor(() => expect(screen.getByText("Never synced")).toBeInTheDocument());
    expect(screen.getByText(/Tally data as of/)).toHaveTextContent("Tally data as of Never");
  });

  it("degrades to a plain message, never a crash, when the fetch fails", async () => {
    vi.spyOn(freshnessApi, "getTallyFreshness").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<DataFreshnessBadge />);
    await waitFor(() => expect(screen.getByText(/not available/i)).toBeInTheDocument());
  });
});
