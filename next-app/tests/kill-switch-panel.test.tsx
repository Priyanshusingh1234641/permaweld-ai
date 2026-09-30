import { describe, expect, it, vi, afterEach } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { KillSwitchPanel } from "@/components/automation/kill-switch-panel";
import { renderWithQueryClient } from "./test-utils";
import * as automationApi from "@/lib/api/automation";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("KillSwitchPanel", () => {
  it('clearly shows "AUTOMATION ENABLED" when inactive', () => {
    renderWithQueryClient(<KillSwitchPanel status={{ active: false, history: [] }} />);
    expect(screen.getByText("AUTOMATION ENABLED")).toBeInTheDocument();
    expect(screen.queryByText("AUTOMATION DISABLED")).not.toBeInTheDocument();
  });

  it('clearly shows "AUTOMATION DISABLED" when active', () => {
    renderWithQueryClient(<KillSwitchPanel status={{ active: true, history: [] }} />);
    expect(screen.getByText("AUTOMATION DISABLED")).toBeInTheDocument();
  });

  it("never activates on a single click — requires an explicit confirmation dialog", async () => {
    const activateSpy = vi.spyOn(automationApi, "activateKillSwitch").mockResolvedValue({ active: true, history: [] });
    const user = userEvent.setup();
    renderWithQueryClient(<KillSwitchPanel status={{ active: false, history: [] }} />);

    await user.click(screen.getByRole("button", { name: /activate automation/i }));
    // The single click only opens the dialog — the mutation must not have fired yet.
    expect(activateSpy).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /confirm activate/i }));
    expect(activateSpy).toHaveBeenCalledTimes(1);
  });

  it("passes the reason field through to the API call, audited", async () => {
    const activateSpy = vi.spyOn(automationApi, "activateKillSwitch").mockResolvedValue({ active: true, history: [] });
    const user = userEvent.setup();
    renderWithQueryClient(<KillSwitchPanel status={{ active: false, history: [] }} />);

    await user.click(screen.getByRole("button", { name: /activate automation/i }));
    await user.type(screen.getByLabelText(/reason/i), "incident response");
    await user.click(screen.getByRole("button", { name: /confirm activate/i }));

    expect(activateSpy).toHaveBeenCalledWith("incident response");
  });

  it("shows the last change's who/when/reason from the audit history", () => {
    renderWithQueryClient(
      <KillSwitchPanel
        status={{
          active: true,
          history: [
            { changed_by: "alice", role: "md", previous_value: false, new_value: true, reason: "drill", timestamp: new Date().toISOString() },
          ],
        }}
      />
    );
    expect(screen.getByText(/alice/)).toBeInTheDocument();
    expect(screen.getByText(/drill/)).toBeInTheDocument();
  });
});
