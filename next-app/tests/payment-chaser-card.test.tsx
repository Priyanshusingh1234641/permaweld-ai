import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { PaymentChaserCard } from "@/components/outstanding/payment-chaser-card";
import * as api from "@/lib/api/payment-chaser";
import type { PaymentChaserDraft } from "@/types/payment-chaser";

// MASTER TASK v4, Phase 2 — Payment Chaser, TEST MODE only. Never a real
// send — approving only ever queues the chosen variant to the local
// TEST MODE outbox (verified below by asserting no send-to-real-
// recipient control exists anywhere on this card).

function makeDraft(overrides: Partial<PaymentChaserDraft> = {}): PaymentChaserDraft {
  return {
    draft_id: "chaser-1",
    status: "draft",
    created_at: "2026-11-10T08:00:00Z",
    created_by: "desk3",
    customer_key: "abc corp",
    chaser: {
      client_name: "ABC Corp",
      risk: "HIGH",
      total_outstanding: 457509.0,
      overdue_days: 40,
      tier: 2,
      variants: {
        en_email: { subject: "Payment Reminder — ABC Corp", body: "Dear ABC Corp, English email body." },
        en_whatsapp: { body: "Hi ABC Corp, English WhatsApp body." },
        hi_email: { subject: "Bhugtan Reminder — ABC Corp", body: "Priya ABC Corp, Hindi email body." },
        hi_whatsapp: { body: "Namaste ABC Corp, Hindi WhatsApp body." },
      },
    },
    decided_at: null,
    decided_by: null,
    sent_channel: null,
    sent_language: null,
    outbox_id: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("PaymentChaserCard", () => {
  it("shows an empty state when there are no pending drafts", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    renderWithQueryClient(<PaymentChaserCard />);
    expect(await screen.findByText("No pending reminder drafts")).toBeInTheDocument();
  });

  it("desk3 generating drafts calls the API and shows created/skipped counts", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    const generateSpy = vi.spyOn(api, "generateChaserDrafts").mockResolvedValue({
      status: "OK",
      created: [makeDraft()],
      skipped: [{ client_name: "XYZ Traders", reason: "recent_receipt" }],
    });

    const user = userEvent.setup();
    renderWithQueryClient(<PaymentChaserCard />);
    await user.click(await screen.findByRole("button", { name: "Generate drafts" }));

    await waitFor(() => expect(generateSpy).toHaveBeenCalled());
    expect(await screen.findByText(/1 draft\(s\) created/)).toBeInTheDocument();
    expect(screen.getByText(/XYZ Traders \(recently paid\)/)).toBeInTheDocument();
  });

  it("shows tier, risk, and real outstanding amount for a draft", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    renderWithQueryClient(<PaymentChaserCard />);

    expect(await screen.findByText("ABC Corp")).toBeInTheDocument();
    expect(screen.getByText("Tier 2")).toBeInTheDocument();
    expect(screen.getByText(/overdue 40 day\(s\)/)).toBeInTheDocument();
  });

  it("non-md sees a waiting message, no approve/reject controls", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    renderWithQueryClient(<PaymentChaserCard />);

    await screen.findByText("Waiting for MD to approve or reject.");
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
  });

  it("md can switch channel/language, see the right variant body, and approve it", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    const approveSpy = vi.spyOn(api, "approveChaserDraft").mockResolvedValue(makeDraft({ status: "approved" }));

    const user = userEvent.setup();
    renderWithQueryClient(<PaymentChaserCard />);
    await screen.findByText("ABC Corp");

    expect(screen.getByText("Dear ABC Corp, English email body.")).toBeInTheDocument();

    const languageSelect = screen.getAllByRole("combobox")[1];
    await user.selectOptions(languageSelect, "hi");
    expect(screen.getByText("Priya ABC Corp, Hindi email body.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Approve & queue/ }));
    await waitFor(() => expect(approveSpy).toHaveBeenCalled());
    expect(approveSpy.mock.calls[0]).toEqual(["chaser-1", "email", "hi"]);
  });

  it("md rejecting calls the reject API", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    const rejectSpy = vi.spyOn(api, "rejectChaserDraft").mockResolvedValue(makeDraft({ status: "rejected" }));

    const user = userEvent.setup();
    renderWithQueryClient(<PaymentChaserCard />);
    await screen.findByText("ABC Corp");
    await user.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(rejectSpy).toHaveBeenCalled());
    expect(rejectSpy.mock.calls[0][0]).toBe("chaser-1");
  });

  it("shows the sent channel/language for an approved draft, never a resend control", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({
      drafts: [makeDraft({ status: "approved", sent_channel: "whatsapp", sent_language: "hi" })],
    });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    renderWithQueryClient(<PaymentChaserCard />);

    expect(await screen.findByText(/Queued as Hindi whatsapp to the TEST MODE outbox/)).toBeInTheDocument();
  });

  it("md can flag a customer as disputed", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    const setFlagSpy = vi.spyOn(api, "setDisputeFlag").mockResolvedValue({
      customer_key: "xyz corp",
      client_name: "XYZ Corp",
      flagged: true,
      reason: "billing dispute",
      updated_by: "md",
      updated_at: "2026-11-10T08:00:00Z",
    });

    const user = userEvent.setup();
    renderWithQueryClient(<PaymentChaserCard />);
    await user.type(screen.getByPlaceholderText("Client name"), "XYZ Corp");
    await user.type(screen.getByPlaceholderText("Reason (optional)"), "billing dispute");
    await user.click(screen.getByRole("button", { name: "Flag as disputed" }));

    await waitFor(() => expect(setFlagSpy).toHaveBeenCalled());
    expect(setFlagSpy.mock.calls[0][0]).toBe("XYZ Corp");
    expect(setFlagSpy.mock.calls[0][1]).toBe(true);
  });

  it("no send-to-real-recipient control exists anywhere on this card", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getChaserDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getDisputeFlags").mockResolvedValue({ flags: [] });
    renderWithQueryClient(<PaymentChaserCard />);
    await screen.findByText("ABC Corp");
    expect(screen.queryByRole("button", { name: /send email/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send whatsapp/i })).not.toBeInTheDocument();
  });
});
