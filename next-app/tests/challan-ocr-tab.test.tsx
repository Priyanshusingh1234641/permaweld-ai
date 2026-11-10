import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { ChallanOcrTab } from "@/components/doc-reader/challan-ocr-tab";
import * as api from "@/lib/api/challan";
import type { ChallanDraft } from "@/types/challan";

// MASTER TASK v4, Phase 3 — Challan Vision OCR. Nothing here is ever
// saved to the real Stock Register directly — approving goes through
// the mocked API only.

function makeDraft(overrides: Partial<ChallanDraft> = {}): ChallanDraft {
  return {
    draft_id: "challan-1",
    status: "draft",
    created_at: "2026-11-10T08:00:00Z",
    created_by: "desk4",
    source_filename: "scan.jpg",
    extraction: {
      challan_no: { value: "CH-101", confidence: "high" },
      challan_date: { value: "2026-11-05", confidence: "high" },
      customer_name: { value: "ABC Corp", confidence: "medium" },
      vehicle_no: { value: "KA-01-AB-1234", confidence: "low" },
      transporter: { value: "Speedy Logistics", confidence: "high" },
      lr_no: { value: "LR-9", confidence: "medium" },
      items: [{ description: "OMEGA 77 5KG", qty: 10, unit: "KG", confidence: "high" }],
    },
    match_report: {
      dispatch_match: { found: true, record: { inv_date: "2026-11-05", inv_no: "CH-101", customer: "ABC Corp" }, mismatches: [] },
      tally_match: { found: true, record: { party: "ABC Corp", date: "2026-11-05" }, mismatches: [] },
    },
    decided_at: null,
    decided_by: null,
    saved_entries: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ChallanOcrTab", () => {
  it("shows an empty state when there are no pending drafts", async () => {
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [] });
    renderWithQueryClient(<ChallanOcrTab />);
    expect(await screen.findByText("No pending challan scans")).toBeInTheDocument();
  });

  it("extracting a file calls the API", async () => {
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [] });
    const extractSpy = vi.spyOn(api, "extractChallan").mockResolvedValue(makeDraft());

    renderWithQueryClient(<ChallanOcrTab />);
    const user = userEvent.setup();
    const file = new File(["fake bytes"], "scan.jpg", { type: "image/jpeg" });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: "Extract" }));

    await waitFor(() => expect(extractSpy).toHaveBeenCalled());
    expect(extractSpy.mock.calls[0][0]).toBe(file);
  });

  it("shows extracted fields with low-confidence badges and real mismatches", async () => {
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    renderWithQueryClient(<ChallanOcrTab />);

    expect(await screen.findByDisplayValue("ABC Corp")).toBeInTheDocument();
    expect(screen.getByText("low confidence")).toBeInTheDocument(); // vehicle_no
    expect(screen.getByText(/a matching row was found/)).toBeInTheDocument();
    expect(screen.getByText(/a matching voucher was found/)).toBeInTheDocument();
  });

  it("shows real mismatches when they exist, never hidden", async () => {
    const draft = makeDraft({
      match_report: {
        dispatch_match: { found: true, record: null, mismatches: ["Customer on challan ('ABC Corp') differs from dispatch report ('XYZ Corp')"] },
        tally_match: { found: false, record: null, mismatches: [] },
      },
    });
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [draft] });
    renderWithQueryClient(<ChallanOcrTab />);

    expect(await screen.findByText(/differs from dispatch report/)).toBeInTheDocument();
    expect(screen.getByText(/no matching voucher found/)).toBeInTheDocument();
  });

  it("saving calls approve with the pre-filled, human-editable entry", async () => {
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    const approveSpy = vi.spyOn(api, "approveChallanDraft").mockResolvedValue(makeDraft({ status: "approved" }));

    renderWithQueryClient(<ChallanOcrTab />);
    const user = userEvent.setup();
    await screen.findByDisplayValue("ABC Corp");
    await user.click(screen.getByRole("button", { name: "Save to Stock Register" }));

    await waitFor(() => expect(approveSpy).toHaveBeenCalled());
    expect(approveSpy.mock.calls[0]).toEqual([
      "challan-1",
      [{ date: "2026-11-05", product: "OMEGA 77 5KG", client_name: "ABC Corp", qty_dispatched: 10, invoice_no: "CH-101", courier: "Speedy Logistics", docket_no: "LR-9" }],
    ]);
  });

  it("unchecking an item excludes it from the saved entries", async () => {
    const draft = makeDraft({
      extraction: {
        ...makeDraft().extraction,
        items: [
          { description: "OMEGA 77 5KG", qty: 10, unit: "KG", confidence: "high" },
          { description: "a misread smudge", qty: 1, unit: null, confidence: "low" },
        ],
      },
    });
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [draft] });
    const approveSpy = vi.spyOn(api, "approveChallanDraft").mockResolvedValue(makeDraft({ status: "approved" }));

    renderWithQueryClient(<ChallanOcrTab />);
    const user = userEvent.setup();
    await screen.findByDisplayValue("ABC Corp");

    const checkboxes = screen.getAllByRole("checkbox");
    await user.click(checkboxes[1]); // uncheck the second (low-confidence) item
    await user.click(screen.getByRole("button", { name: "Save to Stock Register" }));

    await waitFor(() => expect(approveSpy).toHaveBeenCalled());
    expect(approveSpy.mock.calls[0][1]).toHaveLength(1);
    expect(approveSpy.mock.calls[0][1][0].product).toBe("OMEGA 77 5KG");
  });

  it("rejecting calls the reject API", async () => {
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    const rejectSpy = vi.spyOn(api, "rejectChallanDraft").mockResolvedValue(makeDraft({ status: "rejected" }));

    renderWithQueryClient(<ChallanOcrTab />);
    const user = userEvent.setup();
    await screen.findByDisplayValue("ABC Corp");
    await user.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(rejectSpy).toHaveBeenCalled());
    expect(rejectSpy.mock.calls[0][0]).toBe("challan-1");
  });

  it("shows saved entries for an approved draft, never an editable form again", async () => {
    vi.spyOn(api, "getChallanDrafts").mockResolvedValue({
      drafts: [makeDraft({ status: "approved", saved_entries: [{ date: "2026-11-05", product: "OMEGA 77 5KG", client_name: "ABC Corp", qty_dispatched: 10 }] })],
    });
    renderWithQueryClient(<ChallanOcrTab />);

    expect(await screen.findByText("Saved to Stock Register")).toBeInTheDocument();
    expect(screen.getByText(/Saved 1 entry: OMEGA 77 5KG/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save to Stock Register" })).not.toBeInTheDocument();
  });
});
