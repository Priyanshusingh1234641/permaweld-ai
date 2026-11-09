import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { OutstandingUpdateForm } from "@/components/data-entry/outstanding-update-form";
import * as dataEntryApi from "@/lib/api/data-entry";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";

// MASTER TASK v3, Part 7 — the backend check_duplicate_outstanding
// endpoint already existed (Phase 73B) but no form used it. Advisory
// only — never blocks saving.

describe("OutstandingUpdateForm — duplicate check (MASTER TASK v3, Part 7)", () => {
  beforeEach(() => {
    vi.spyOn(dataEntryApi, "getOutstandingSummary").mockResolvedValue({ pending: [] });
    vi.spyOn(dataEntryApi, "getClientListForOutstanding").mockResolvedValue({ clients: ["Acme Co"] });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("shows a real duplicate warning from the backend, debounced", async () => {
    vi.spyOn(dataEntryApi, "checkDuplicate").mockResolvedValue({ found: true, messages: ["Client 'Acme Co' already has a payment recorded for a matching amount (Rs 1,000.00)!"] });
    renderWithQueryClient(<OutstandingUpdateForm meta={EMPTY_DATA_ENTRY_META} />);

    const user = userEvent.setup();
    await screen.findByText("Acme Co");
    await user.selectOptions(screen.getByText("-- Select Client --").closest("select")!, "Acme Co");
    const amountInput = screen.getByDisplayValue("0");
    await user.clear(amountInput);
    await user.type(amountInput, "1000");

    await waitFor(() => expect(dataEntryApi.checkDuplicate).toHaveBeenCalledWith("outstanding", expect.objectContaining({ client_name: "Acme Co" })), { timeout: 1000 });
    expect(await screen.findByText(/already has a payment recorded/)).toBeInTheDocument();
  });

  it("never calls the duplicate check with no client selected", async () => {
    const spy = vi.spyOn(dataEntryApi, "checkDuplicate").mockResolvedValue({ found: false, messages: [] });
    renderWithQueryClient(<OutstandingUpdateForm meta={EMPTY_DATA_ENTRY_META} />);
    await new Promise((r) => setTimeout(r, 500));
    expect(spy).not.toHaveBeenCalled();
  });
});
