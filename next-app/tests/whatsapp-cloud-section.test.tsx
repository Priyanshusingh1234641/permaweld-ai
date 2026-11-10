import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { WhatsAppCloudSection } from "@/components/settings/whatsapp-cloud-section";
import * as api from "@/lib/api/whatsapp-cloud";
import type { WhatsAppOutboundDraft } from "@/types/whatsapp-cloud";

// MASTER TASK v4, Phase 6 — WhatsApp Cloud API. Nothing here ever sends
// a real message — the approve flow goes through the mocked API only.

function makeStatus(overrides: Partial<ReturnType<typeof baseStatus>> = {}) {
  return { ...baseStatus(), ...overrides };
}
function baseStatus() {
  return {
    whatsapp_enabled: false,
    kill_switch_active: false,
    configured: { access_token: false, phone_number_id: false, app_secret: false, verify_token: false, business_account_id: false },
    approved_templates: ["payment_reminder", "quotation_ready", "rfq_acknowledgement"],
  };
}

function makeDraft(overrides: Partial<WhatsAppOutboundDraft> = {}): WhatsAppOutboundDraft {
  return {
    draft_id: "wa-1",
    status: "draft",
    created_at: "2026-11-10T08:00:00Z",
    created_by: "md_user",
    template_name: "rfq_acknowledgement",
    to_number: "919999999999",
    params: {},
    decided_at: null,
    decided_by: null,
    send_result: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("WhatsAppCloudSection", () => {
  it("shows disabled status and no app-secret/verify-token warnings", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [] });
    renderWithQueryClient(<WhatsAppCloudSection />);

    expect(await screen.findByText("disabled")).toBeInTheDocument();
    expect(screen.getByText("app secret not configured")).toBeInTheDocument();
    expect(screen.getByText("verify token not configured")).toBeInTheDocument();
  });

  it("shows an empty state when there are no pending drafts", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [] });
    renderWithQueryClient(<WhatsAppCloudSection />);
    expect(await screen.findByText("No pending outbound drafts")).toBeInTheDocument();
  });

  it("queuing a draft calls the API with the selected template and number", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [] });
    const queueSpy = vi.spyOn(api, "queueWhatsAppOutboundDraft").mockResolvedValue(makeDraft());

    renderWithQueryClient(<WhatsAppCloudSection />);
    const user = userEvent.setup();
    await screen.findByText("disabled");
    await user.type(screen.getByPlaceholderText("Recipient number"), "919999999999");
    await user.click(screen.getByRole("button", { name: "Queue draft" }));

    await waitFor(() => expect(queueSpy).toHaveBeenCalled());
    expect(queueSpy.mock.calls[0]).toEqual(["payment_reminder", "919999999999", {}]);
  });

  it("shows a pending draft with approve/reject controls", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    renderWithQueryClient(<WhatsAppCloudSection />);

    expect(await screen.findByText(/919999999999/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
  });

  it("approving calls the API", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    const approveSpy = vi.spyOn(api, "approveWhatsAppOutboundDraft").mockResolvedValue(makeDraft({ status: "approved" }));

    renderWithQueryClient(<WhatsAppCloudSection />);
    const user = userEvent.setup();
    await screen.findByText(/919999999999/);
    await user.click(screen.getByRole("button", { name: "Approve" }));

    await waitFor(() => expect(approveSpy).toHaveBeenCalled());
    expect(approveSpy.mock.calls[0][0]).toBe("wa-1");
  });

  it("rejecting calls the API", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    const rejectSpy = vi.spyOn(api, "rejectWhatsAppOutboundDraft").mockResolvedValue(makeDraft({ status: "rejected" }));

    renderWithQueryClient(<WhatsAppCloudSection />);
    const user = userEvent.setup();
    await screen.findByText(/919999999999/);
    await user.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(rejectSpy).toHaveBeenCalled());
    expect(rejectSpy.mock.calls[0][0]).toBe("wa-1");
  });

  it("never shows a send-to-real-recipient control anywhere", async () => {
    vi.spyOn(api, "getWhatsAppCloudStatus").mockResolvedValue(makeStatus());
    vi.spyOn(api, "getWhatsAppOutboundDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    renderWithQueryClient(<WhatsAppCloudSection />);
    await screen.findByText(/919999999999/);
    expect(screen.queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
  });
});
