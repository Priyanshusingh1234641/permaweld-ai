// Owner request, 2026-12-14 — voice must not stop silently.
//
// The banner's job is narrow and the failure it guards against is
// specific: when Sarvam credits run out, use-speech-synthesis.ts falls
// back to the browser's own voice, so speech KEEPS WORKING in a worse
// voice and nobody notices. These assert the banner appears exactly
// when someone has to do something, and stays out of the way otherwise.
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { SarvamCreditBanner } from "@/components/dashboard/sarvam-credit-banner";
import * as api from "@/lib/api/voice-tts";
import type { SarvamCreditState } from "@/lib/api/voice-tts";

function state(over: Partial<SarvamCreditState> = {}): SarvamCreditState {
  return {
    status: "ok",
    headline: "Sarvam credits OK",
    note: "Estimated Sarvam credit left: about Rs 4,000.",
    estimate: { tracked: true, is_estimate: true, estimated_remaining_inr: 4000 },
    ...over,
  };
}

function renderBanner() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <SarvamCreditBanner />
    </QueryClientProvider>,
  );
}

describe("the Sarvam credit banner", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("shows nothing while credits are fine", async () => {
    vi.spyOn(api, "getSarvamCreditState").mockResolvedValue(state());
    renderBanner();
    // A permanent "all good" strip is banner blindness; the next real
    // warning would be read as furniture.
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByTestId("sarvam-credit-banner")).not.toBeInTheDocument();
  });

  it("shows nothing when the balance is simply not tracked", async () => {
    vi.spyOn(api, "getSarvamCreditState").mockResolvedValue(
      state({ status: "unknown", headline: "Sarvam credit balance not tracked", estimate: { tracked: false } }),
    );
    renderBanner();
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByTestId("sarvam-credit-banner")).not.toBeInTheDocument();
  });

  it("warns, without alarming, when the estimate is low", async () => {
    vi.spyOn(api, "getSarvamCreditState").mockResolvedValue(
      state({
        status: "low",
        headline: "Sarvam credits running low — about Rs 100 left (estimate)",
        note: "This is an ESTIMATE, not a reading — Sarvam publishes no balance API.",
        estimate: { tracked: true, is_estimate: true, estimated_remaining_inr: 100, is_low: true },
      }),
    );
    renderBanner();
    const banner = await screen.findByTestId("sarvam-credit-banner");
    expect(banner).toHaveTextContent("running low");
    // It must not claim to be a reading.
    expect(banner).toHaveTextContent("ESTIMATE");
    expect(banner).toHaveTextContent("Voice is still working right now");
  });

  it("says plainly that voice has stopped when credits are gone", async () => {
    vi.spyOn(api, "getSarvamCreditState").mockResolvedValue(
      state({
        status: "exhausted",
        headline: "Voice has stopped — Sarvam credits are empty",
        note: "Retrying does not help.",
        estimate: { tracked: false },
      }),
    );
    renderBanner();
    const banner = await screen.findByTestId("sarvam-credit-banner");
    expect(banner).toHaveTextContent("Voice has stopped");
    expect(banner).toHaveTextContent("Settings");
    expect(banner).toHaveTextContent("Billing");
    // It is an alert, not a note — screen readers must interrupt.
    expect(banner).toHaveAttribute("role", "alert");
  });

  it("renders the backend's wording rather than inventing its own", async () => {
    // The email and the banner must never describe the same state
    // differently, so the sentence comes from one place.
    const note = "a very specific backend sentence about credits";
    vi.spyOn(api, "getSarvamCreditState").mockResolvedValue(
      state({ status: "exhausted", headline: "h", note, estimate: { tracked: false } }),
    );
    renderBanner();
    expect(await screen.findByText(note)).toBeInTheDocument();
  });
});
