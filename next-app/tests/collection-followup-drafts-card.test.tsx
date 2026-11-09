import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { CollectionFollowupDraftsCard } from "@/components/outstanding/collection-followup-drafts-card";
import * as api from "@/lib/api/collection-intelligence";

// MASTER TASK v3, Part 8 — Collections Agent, draft mode only.

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CollectionFollowupDraftsCard", () => {
  it("shows an honest empty state when no customer is currently high/critical risk", async () => {
    vi.spyOn(api, "getCollectionFollowupDrafts").mockResolvedValue({ status: "OK", drafts: [] });
    renderWithQueryClient(<CollectionFollowupDraftsCard />);
    expect(await screen.findByText("No drafts right now")).toBeInTheDocument();
  });

  it("renders a real draft's client, risk, outstanding amount, and body", async () => {
    vi.spyOn(api, "getCollectionFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [
        {
          client_name: "VALV Technologies",
          risk: "CRITICAL",
          total_outstanding: 4575096.54,
          subject: "Payment Reminder — VALV Technologies",
          body: "Dear VALV Technologies, ... Rs 45,75,096.54 ...",
        },
      ],
    });
    renderWithQueryClient(<CollectionFollowupDraftsCard />);
    expect(await screen.findByText("VALV Technologies")).toBeInTheDocument();
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
    expect(screen.getByText(/Rs 45,75,096.54/)).toBeInTheDocument();
  });

  it("queues drafts to the local TEST MODE outbox only, never a real send", async () => {
    vi.spyOn(api, "getCollectionFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [{ client_name: "VALV Technologies", risk: "CRITICAL", total_outstanding: 500000, subject: "s", body: "b" }],
    });
    const queueSpy = vi.spyOn(api, "queueCollectionFollowupDrafts").mockResolvedValue({
      status: "OK",
      queued: [{ client_name: "VALV Technologies", outbox_id: "abc123" }],
    });
    const user = userEvent.setup();
    renderWithQueryClient(<CollectionFollowupDraftsCard />);

    const button = await screen.findByRole("button", { name: "Queue all 1 draft(s) (TEST MODE)" });
    await user.click(button);

    await waitFor(() => expect(queueSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Queued 1 notification\(s\) to the local TEST MODE outbox/)).toBeInTheDocument();
  });

  it("shows an error state with retry when drafts fail to load", async () => {
    vi.spyOn(api, "getCollectionFollowupDrafts").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<CollectionFollowupDraftsCard />);
    expect(await screen.findByText("Could not load follow-up drafts.")).toBeInTheDocument();
  });

  it("no send-to-real-recipient control exists anywhere on this card", async () => {
    vi.spyOn(api, "getCollectionFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [{ client_name: "VALV Technologies", risk: "CRITICAL", total_outstanding: 500000, subject: "s", body: "b" }],
    });
    renderWithQueryClient(<CollectionFollowupDraftsCard />);
    await screen.findByText("VALV Technologies");
    expect(screen.queryByRole("button", { name: /send email/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send whatsapp/i })).not.toBeInTheDocument();
  });
});
