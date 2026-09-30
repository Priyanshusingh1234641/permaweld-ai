import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { SendDailyBriefingButton } from "@/components/dashboard/send-daily-briefing-button";
import * as notificationsApi from "@/lib/api/notifications";

// Phase 12, Part 8 — MD Daily Briefing manual send button. Confirms the
// UI never sends without an explicit recipient AND an explicit confirm
// click, and honestly surfaces a Kill-Switch "skipped" result rather than
// implying success.

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SendDailyBriefingButton", () => {
  it("does not show a recipient input or send action until explicitly opened", () => {
    renderWithQueryClient(<SendDailyBriefingButton />);
    expect(screen.queryByPlaceholderText("recipient@example.com")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Send Daily Briefing/ })).toBeInTheDocument();
  });

  it("requires a typed recipient before the confirm button is enabled", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(<SendDailyBriefingButton />);
    await user.click(screen.getByRole("button", { name: /Send Daily Briefing/ }));
    expect(screen.getByRole("button", { name: /Confirm & Send/ })).toBeDisabled();
    await user.type(screen.getByPlaceholderText("recipient@example.com"), "md@example.com");
    expect(screen.getByRole("button", { name: /Confirm & Send/ })).not.toBeDisabled();
  });

  it("sends only the explicitly typed recipient on confirm", async () => {
    const spy = vi.spyOn(notificationsApi, "sendDailyBriefing").mockResolvedValue({ status: "sent", recipients: ["md@example.com"] });
    const user = userEvent.setup();
    renderWithQueryClient(<SendDailyBriefingButton />);
    await user.click(screen.getByRole("button", { name: /Send Daily Briefing/ }));
    await user.type(screen.getByPlaceholderText("recipient@example.com"), "md@example.com");
    await user.click(screen.getByRole("button", { name: /Confirm & Send/ }));
    expect(spy.mock.calls[0][0]).toEqual(["md@example.com"]);
    expect(await screen.findByText(/Sent to md@example.com/)).toBeInTheDocument();
  });

  it("honestly shows a skipped result when the Kill Switch is active, not a false success", async () => {
    vi.spyOn(notificationsApi, "sendDailyBriefing").mockResolvedValue({ status: "skipped", reason: "Automation kill switch is active." });
    const user = userEvent.setup();
    renderWithQueryClient(<SendDailyBriefingButton />);
    await user.click(screen.getByRole("button", { name: /Send Daily Briefing/ }));
    await user.type(screen.getByPlaceholderText("recipient@example.com"), "md@example.com");
    await user.click(screen.getByRole("button", { name: /Confirm & Send/ }));
    expect(await screen.findByText(/Not sent — Automation kill switch is active/)).toBeInTheDocument();
  });

  it("can be cancelled without sending anything", async () => {
    const spy = vi.spyOn(notificationsApi, "sendDailyBriefing");
    const user = userEvent.setup();
    renderWithQueryClient(<SendDailyBriefingButton />);
    await user.click(screen.getByRole("button", { name: /Send Daily Briefing/ }));
    await user.type(screen.getByPlaceholderText("recipient@example.com"), "md@example.com");
    await user.click(screen.getByRole("button", { name: /Cancel/ }));
    expect(spy).not.toHaveBeenCalled();
    expect(screen.queryByPlaceholderText("recipient@example.com")).not.toBeInTheDocument();
  });
});
