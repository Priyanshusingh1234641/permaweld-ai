import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { SmartQuotationPanel } from "@/components/quotation/smart-quotation-panel";
import * as dataEntryApi from "@/lib/api/data-entry";
import { EMPTY_QUOTATION_CLIENT, EMPTY_QUOTATION_ITEM } from "@/types/quotation";

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("SmartQuotationPanel", () => {
  it("shows a validation warning for a missing customer name and never calls the duplicate check", () => {
    const spy = vi.spyOn(dataEntryApi, "checkDuplicate");
    renderWithQueryClient(
      <SmartQuotationPanel category="Product" client={EMPTY_QUOTATION_CLIENT} items={[EMPTY_QUOTATION_ITEM]} svc={{ qty: 0, rate: 0 }} addPf={false} />
    );
    expect(screen.getByText(/Missing Customer/)).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled(); // disabled while no customer name / zero subtotal
  });

  it("shows no warnings for a fully valid quotation", () => {
    renderWithQueryClient(
      <SmartQuotationPanel
        category="Product"
        client={{ ...EMPTY_QUOTATION_CLIENT, name: "Acme Ltd" }}
        items={[{ ...EMPTY_QUOTATION_ITEM, product: "Omega 22", qty: 2, rate: 500 }]}
        svc={{ qty: 0, rate: 0 }}
        addPf={false}
      />
    );
    expect(screen.getByText("No validation warnings.")).toBeInTheDocument();
  });

  it("shows NO SIMILAR QUOTATION FOUND once the debounced check resolves with no match", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(dataEntryApi, "checkDuplicate").mockResolvedValue({ found: false, messages: [] });

    renderWithQueryClient(
      <SmartQuotationPanel
        category="Product"
        client={{ ...EMPTY_QUOTATION_CLIENT, name: "Acme Ltd" }}
        items={[{ ...EMPTY_QUOTATION_ITEM, product: "Omega 22", qty: 2, rate: 500 }]}
        svc={{ qty: 0, rate: 0 }}
        addPf={false}
      />
    );

    await vi.advanceTimersByTimeAsync(400);
    expect(await screen.findByText("NO SIMILAR QUOTATION FOUND")).toBeInTheDocument();
  });

  it("shows POSSIBLE DUPLICATE with the real explanation, and never blocks generation", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(dataEntryApi, "checkDuplicate").mockResolvedValue({ found: true, messages: ["Client 'Acme Ltd' already has 2 quotation(s) on 2026-09-04!"] });

    renderWithQueryClient(
      <SmartQuotationPanel
        category="Product"
        client={{ ...EMPTY_QUOTATION_CLIENT, name: "Acme Ltd" }}
        items={[{ ...EMPTY_QUOTATION_ITEM, product: "Omega 22", qty: 2, rate: 500 }]}
        svc={{ qty: 0, rate: 0 }}
        addPf={false}
      />
    );

    await vi.advanceTimersByTimeAsync(400);
    expect(await screen.findByText("POSSIBLE DUPLICATE")).toBeInTheDocument();
    expect(screen.getByText(/already has 2 quotation/)).toBeInTheDocument();
    expect(screen.getByText(/does not block generating/)).toBeInTheDocument();
  });
});
