import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { SalesEntryForm } from "@/components/data-entry/sales-entry-form";
import * as dataEntryApi from "@/lib/api/data-entry";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";

// MASTER TASK v3, Part 7 — "voice entry with tap-to-save." Voice only
// ever pre-fills form fields; the real Save button (unchanged) is the
// only path that writes anything.

let mockOnResult: ((transcript: string) => void) | undefined;
const mockStart = vi.fn();
const mockStop = vi.fn();

vi.mock("@/hooks/use-voice-recognition", () => ({
  useVoiceRecognition: (onResult: (transcript: string) => void) => {
    mockOnResult = onResult;
    return { status: "idle", transcript: "", errorMessage: null, isSupported: true, start: mockStart, stop: mockStop, reset: vi.fn() };
  },
}));

describe("SalesEntryForm — voice fill (MASTER TASK v3, Part 7)", () => {
  beforeEach(() => {
    mockOnResult = undefined;
    vi.spyOn(dataEntryApi, "checkDuplicate").mockResolvedValue({ found: false, messages: [] });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows the Fill by Voice button when speech recognition is supported", () => {
    renderWithQueryClient(<SalesEntryForm meta={EMPTY_DATA_ENTRY_META} />);
    expect(screen.getByText("Fill by Voice")).toBeInTheDocument();
  });

  it("clicking Fill by Voice starts recognition", async () => {
    renderWithQueryClient(<SalesEntryForm meta={EMPTY_DATA_ENTRY_META} />);
    const user = userEvent.setup();
    await user.click(screen.getByText("Fill by Voice"));
    expect(mockStart).toHaveBeenCalledOnce();
  });

  it("a real transcript result pre-fills the form fields, never auto-saves", async () => {
    vi.spyOn(dataEntryApi, "voiceParseSales").mockResolvedValue({
      status: "OK",
      draft: { client_name: "Tamilnadu Newsprint", product: "Omega 77", quantity: 50, rate: 500 },
      transcript: "add sales entry for tamilnadu newsprint fifty units omega 77 at five hundred",
    });
    renderWithQueryClient(<SalesEntryForm meta={EMPTY_DATA_ENTRY_META} />);

    mockOnResult!("add sales entry for tamilnadu newsprint fifty units omega 77 at five hundred");

    await waitFor(() => expect(screen.getByDisplayValue("Tamilnadu Newsprint")).toBeInTheDocument());
    expect(screen.getByDisplayValue("Omega 77")).toBeInTheDocument();
    expect(screen.getByText(/review before saving/)).toBeInTheDocument();
    // Never auto-saved — the save mutation is never triggered by voice.
    expect(screen.queryByText(/Saved! Grand Total/)).not.toBeInTheDocument();
  });

  it("an UNAVAILABLE result shows the honest reason, never a fabricated draft", async () => {
    vi.spyOn(dataEntryApi, "voiceParseSales").mockResolvedValue({ status: "UNAVAILABLE", reason: "Could not understand a sales entry from what was said — please fill the form manually." });
    renderWithQueryClient(<SalesEntryForm meta={EMPTY_DATA_ENTRY_META} />);

    mockOnResult!("mumble mumble");

    expect(await screen.findByText(/Could not understand a sales entry/)).toBeInTheDocument();
  });
});
