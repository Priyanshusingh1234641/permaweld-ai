import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { LoginHistoryTab } from "@/components/admin/login-history-tab";
import * as adminApi from "@/lib/api/admin";
import type { LoginHistoryRow } from "@/types/admin";

// Multi-person accounts — login history's `name` column is now the
// PERSON who logged in (not the shared account), so this "usage report"
// breakdown is a real per-person count.

afterEach(() => {
  vi.restoreAllMocks();
});

function row(partial: Partial<LoginHistoryRow>): LoginHistoryRow {
  return { date: "01-Jan-2026", time: "10:00:00 AM", username: "md", role: "md", name: "md", status: "success", ...partial };
}

describe("LoginHistoryTab — per-person breakdown", () => {
  it("counts successful logins per PERSON name, not per account username", async () => {
    vi.spyOn(adminApi, "getLoginHistory").mockResolvedValue({
      history: [
        row({ username: "md", name: "Demo Person 02", status: "success" }),
        row({ username: "md", name: "Demo Person 02", status: "success" }),
        row({ username: "md", name: "Priyanshu", status: "success" }),
      ],
    });
    renderWithQueryClient(<LoginHistoryTab />);

    const heading = await screen.findByText("Logins by person");
    const breakdown = heading.parentElement!;
    expect(within(breakdown).getByText("Demo Person 02").closest("span")!.textContent).toBe("Demo Person 02 2");
    expect(within(breakdown).getByText("Priyanshu").closest("span")!.textContent).toBe("Priyanshu 1");
  });

  it("never counts a failed attempt toward a person's own total (no person is known yet at that point)", async () => {
    vi.spyOn(adminApi, "getLoginHistory").mockResolvedValue({
      history: [
        row({ username: "md", name: "MD Account", status: "failed" }),
        row({ username: "md", name: "Demo Person 02", status: "success" }),
      ],
    });
    renderWithQueryClient(<LoginHistoryTab />);

    const heading = await screen.findByText("Logins by person");
    const breakdown = heading.parentElement!;
    expect(within(breakdown).queryByText("MD Account")).not.toBeInTheDocument();
    expect(within(breakdown).getByText("Demo Person 02").closest("span")!.textContent).toBe("Demo Person 02 1");
  });

  it("does not render the breakdown section when there are zero successful logins", async () => {
    vi.spyOn(adminApi, "getLoginHistory").mockResolvedValue({
      history: [row({ status: "failed" })],
    });
    renderWithQueryClient(<LoginHistoryTab />);

    await screen.findByText("Total Records:");
    expect(screen.queryByText("Logins by person")).not.toBeInTheDocument();
  });
});
