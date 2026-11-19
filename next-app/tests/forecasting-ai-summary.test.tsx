import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import * as forecastingApi from "@/lib/api/forecasting";
import ForecastingPage from "@/app/(dashboard)/forecasting/page";

// RequireRole (components/shared/auth-guard.tsx) calls useRouter()
// internally — same mocking convention as command-deck-page.test.tsx.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

// RBAC audit fix (2026-11-19, Fix 5) — the AI Strategic Summary section
// of the Forecasting page: a visible loading state (not just changed
// button text), the button becoming "Regenerate" once a summary exists
// (bypassing the backend's cache on that explicit click), and a
// "Generated <relative time>" label once one comes back.

function loginAsMd() {
  useAuthStore.setState({ accessToken: "t", user: { username: "md1", role: "md", name: "MD" } });
}

describe("Forecasting — AI Strategic Summary (Fix 5)", () => {
  beforeEach(() => {
    loginAsMd();
    // RevenueTab (the default-active tab) mounts and calls these — never
    // resolved values asserted on here, just kept quiet/non-erroring so
    // they don't interfere with the AI-summary assertions below.
    vi.spyOn(forecastingApi, "getRevenueForecast").mockResolvedValue({ forecast: 0, confidence: "Low", trend: "flat" });
    vi.spyOn(forecastingApi, "getStockDemand").mockResolvedValue({ rows: [] });
    vi.spyOn(forecastingApi, "getBusinessRisks").mockResolvedValue({ risks: [] });
  });

  afterEach(() => {
    useAuthStore.setState({ accessToken: null, user: null });
    vi.restoreAllMocks();
  });

  it("shows a spinner and the real ~30-35s copy while pending, not just static button text", async () => {
    let resolveSummary!: (v: { summary: string; generatedAt: string }) => void;
    vi.spyOn(forecastingApi, "getAiForecastSummary").mockImplementation(() => new Promise((r) => (resolveSummary = r)));
    const user = userEvent.setup();
    renderWithQueryClient(<ForecastingPage />);

    await user.click(screen.getByRole("button", { name: /get ai strategic summary/i }));

    const pendingBtn = screen.getByRole("button", { name: /asking ai/i });
    expect(pendingBtn.querySelector("svg")).toBeInTheDocument(); // the Loader2 spinner
    expect(pendingBtn).toBeDisabled();

    resolveSummary({ summary: "done", generatedAt: new Date().toISOString() });
    await screen.findByText("done");
  });

  it("calls getAiForecastSummary(false) on the first click", async () => {
    vi.spyOn(forecastingApi, "getAiForecastSummary").mockResolvedValue({ summary: "a summary", generatedAt: new Date().toISOString() });
    const user = userEvent.setup();
    renderWithQueryClient(<ForecastingPage />);

    await user.click(screen.getByRole("button", { name: /get ai strategic summary/i }));

    await waitFor(() => expect(forecastingApi.getAiForecastSummary).toHaveBeenCalledWith(false));
  });

  it("shows the summary and a 'Generated …' label, and the button becomes Regenerate", async () => {
    const generatedAt = new Date(Date.now() - 5 * 60_000).toISOString(); // 5 minutes ago
    vi.spyOn(forecastingApi, "getAiForecastSummary").mockResolvedValue({ summary: "a real strategic summary", generatedAt });
    const user = userEvent.setup();
    renderWithQueryClient(<ForecastingPage />);

    await user.click(screen.getByRole("button", { name: /get ai strategic summary/i }));

    await screen.findByText("a real strategic summary");
    expect(screen.getByText(/generated 5m ago/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^regenerate$/i })).toBeInTheDocument();
  });

  it("clicking Regenerate calls getAiForecastSummary(true) — an explicit cache bypass, not a plain refetch", async () => {
    vi.spyOn(forecastingApi, "getAiForecastSummary").mockResolvedValue({ summary: "cached summary", generatedAt: new Date().toISOString() });
    const user = userEvent.setup();
    renderWithQueryClient(<ForecastingPage />);
    await user.click(screen.getByRole("button", { name: /get ai strategic summary/i }));
    await screen.findByText("cached summary");

    vi.mocked(forecastingApi.getAiForecastSummary).mockResolvedValue({ summary: "freshly regenerated", generatedAt: new Date().toISOString() });
    await user.click(screen.getByRole("button", { name: /^regenerate$/i }));

    await waitFor(() => expect(forecastingApi.getAiForecastSummary).toHaveBeenLastCalledWith(true));
    await screen.findByText("freshly regenerated");
  });

  it("shows a real inline error instead of failing silently", async () => {
    vi.spyOn(forecastingApi, "getAiForecastSummary").mockRejectedValue(new Error("timed out"));
    const user = userEvent.setup();
    renderWithQueryClient(<ForecastingPage />);

    await user.click(screen.getByRole("button", { name: /get ai strategic summary/i }));

    await screen.findByText(/could not generate a summary/i);
  });
});
