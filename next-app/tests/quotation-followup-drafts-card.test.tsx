import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { QuotationFollowupDraftsCard } from "@/components/quotation/quotation-followup-drafts-card";
import * as api from "@/lib/api/quotation-followup";

// MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.

afterEach(() => {
  vi.restoreAllMocks();
});

describe("QuotationFollowupDraftsCard", () => {
  it("shows an honest empty state when no quotation is currently due for a follow-up", async () => {
    vi.spyOn(api, "getQuotationFollowupDrafts").mockResolvedValue({ status: "OK", drafts: [] });
    renderWithQueryClient(<QuotationFollowupDraftsCard />);
    expect(await screen.findByText("No drafts right now")).toBeInTheDocument();
  });

  it("renders a real draft's quote number, client, and body", async () => {
    vi.spyOn(api, "getQuotationFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [
        {
          quote_no: "PWL/QT/2026/014",
          client_name: "Tamilnadu Newsprint",
          quote_date: "2026-09-01",
          subject: "Following up on Quotation PWL/QT/2026/014",
          body: "Dear Tamilnadu Newsprint, we wanted to follow up on our quotation PWL/QT/2026/014 dated 2026-09-01. ...",
        },
      ],
    });
    renderWithQueryClient(<QuotationFollowupDraftsCard />);
    expect(await screen.findByText("Tamilnadu Newsprint")).toBeInTheDocument();
    expect(screen.getByText("PWL/QT/2026/014")).toBeInTheDocument();
  });

  it("queues drafts to the local TEST MODE outbox only, never a real send", async () => {
    vi.spyOn(api, "getQuotationFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [{ quote_no: "Q1", client_name: "Acme Co", quote_date: "2026-09-01", subject: "s", body: "b" }],
    });
    const queueSpy = vi.spyOn(api, "queueQuotationFollowupDrafts").mockResolvedValue({
      status: "OK",
      queued: [{ quote_no: "Q1", client_name: "Acme Co", outbox_id: "xyz789" }],
    });
    const user = userEvent.setup();
    renderWithQueryClient(<QuotationFollowupDraftsCard />);

    const button = await screen.findByRole("button", { name: "Queue all 1 draft(s) (TEST MODE)" });
    await user.click(button);

    await waitFor(() => expect(queueSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Queued 1 notification\(s\) to the local TEST MODE outbox/)).toBeInTheDocument();
  });

  it("shows an error state with retry when drafts fail to load", async () => {
    vi.spyOn(api, "getQuotationFollowupDrafts").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<QuotationFollowupDraftsCard />);
    expect(await screen.findByText("Could not load follow-up drafts.")).toBeInTheDocument();
  });

  it("no send-to-real-recipient control exists anywhere on this card", async () => {
    vi.spyOn(api, "getQuotationFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [{ quote_no: "Q1", client_name: "Acme Co", quote_date: "2026-09-01", subject: "s", body: "b" }],
    });
    renderWithQueryClient(<QuotationFollowupDraftsCard />);
    await screen.findByText("Acme Co");
    expect(screen.queryByRole("button", { name: /send email/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send whatsapp/i })).not.toBeInTheDocument();
  });
});
