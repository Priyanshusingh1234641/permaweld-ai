import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { UsersTab } from "@/components/admin/users-tab";
import { useAuthStore } from "@/stores/auth-store";
import * as adminApi from "@/lib/api/admin";
import { ApiError } from "@/lib/api/client";
import type { AdminUserRow } from "@/types/admin";

// Bug-fix verification: /admin/users "Reset Password" previously disabled
// Save as soon as the typed password was under 8 characters with ZERO
// visible explanation anywhere — this locks in the fix (always-visible
// helper text with the real rule, plus an inline error once typing
// starts) and the companion delete-safety fix (typed-username
// confirmation; disabled for self and for the last remaining md).

function usersFixture(): Record<string, AdminUserRow> {
  return {
    md1: { role: "md", name: "MD One", desk: "Office" },
    md2: { role: "md", name: "MD Two", desk: "Office" },
    desk4: { role: "desk4", name: "Desk Four", desk: "Stock" },
  };
}

function loginAs(username: string, role: "md" | "desk1" | "desk2" | "desk3" | "desk4" = "md") {
  useAuthStore.setState({ accessToken: "t", user: { username, role, name: username } });
}

describe("UsersTab", () => {
  beforeEach(() => {
    loginAs("md1");
    vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersFixture() });
    vi.spyOn(adminApi, "resetUserPassword").mockResolvedValue({ status: "ok" });
    vi.spyOn(adminApi, "deleteUser").mockResolvedValue({ status: "ok" });
  });

  afterEach(() => {
    useAuthStore.setState({ accessToken: null, user: null });
    vi.restoreAllMocks();
  });

  describe("Reset Password — the reported bug", () => {
    it("shows the real rule as helper text as soon as the field opens, before anything is typed", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /reset password/i }));

      expect(screen.getByText("Minimum 8 characters.")).toBeInTheDocument();
    });

    it("shows an inline error explaining exactly why Save is disabled once typing starts short", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /reset password/i }));
      await user.type(within(row).getByPlaceholderText("New password"), "short1");

      expect(screen.getByText("Password must be at least 8 characters (currently 6).")).toBeInTheDocument();
      expect(within(row).getByRole("button", { name: /^save$/i })).toBeDisabled();
    });

    it("clears the error and enables Save once the real rule (8 chars) is met", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /reset password/i }));
      await user.type(within(row).getByPlaceholderText("New password"), "exactly8");

      expect(screen.queryByText(/must be at least/i)).not.toBeInTheDocument();
      expect(within(row).getByRole("button", { name: /^save$/i })).not.toBeDisabled();
    });

    it("saving calls the real API with the exact username and password, then shows success", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /reset password/i }));
      await user.type(within(row).getByPlaceholderText("New password"), "brandnewpw");
      await user.click(within(row).getByRole("button", { name: /^save$/i }));

      await waitFor(() => expect(adminApi.resetUserPassword).toHaveBeenCalled());
      expect(vi.mocked(adminApi.resetUserPassword).mock.calls[0]).toEqual(["desk4", "brandnewpw"]);
      await screen.findByText("Password reset for desk4");
    });

    it("a failed reset surfaces a real inline error instead of failing silently", async () => {
      vi.spyOn(adminApi, "resetUserPassword").mockRejectedValue(new ApiError(400, { error: "Something went wrong" }));
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /reset password/i }));
      await user.type(within(row).getByPlaceholderText("New password"), "brandnewpw");
      await user.click(within(row).getByRole("button", { name: /^save$/i }));

      await screen.findByText("Something went wrong");
    });
  });

  describe("Delete — confirmation and safety guards", () => {
    it("disables Delete for the currently logged-in user's own row", async () => {
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const ownRow = screen.getByText("md1").closest("div")!.parentElement!;
      expect(within(ownRow).getByRole("button", { name: /delete/i })).toBeDisabled();
    });

    it("disables Delete for the last remaining md user, even for a different logged-in md", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: { md1: usersFixture().md1, desk4: usersFixture().desk4 } });
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("md1").closest("div")!.parentElement!;
      const deleteBtn = within(row).getByRole("button", { name: /delete/i });
      expect(deleteBtn).toBeDisabled();
      expect(deleteBtn).toHaveAttribute("title", "You cannot delete your own account.");
    });

    it("requires typing the exact username before Confirm delete enables", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /delete/i }));

      expect(screen.getByText(/Delete user "desk4"\?/i)).toBeInTheDocument();
      const confirmBtn = screen.getByRole("button", { name: /confirm delete/i });
      expect(confirmBtn).toBeDisabled();

      const typeField = screen.getByPlaceholderText("desk4");
      await user.type(typeField, "wrongname");
      expect(confirmBtn).toBeDisabled();

      await user.clear(typeField);
      await user.type(typeField, "desk4");
      expect(confirmBtn).not.toBeDisabled();
    });

    it("confirming calls the real delete API only after the typed username matches exactly", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /delete/i }));
      await user.type(screen.getByPlaceholderText("desk4"), "desk4");
      await user.click(screen.getByRole("button", { name: /confirm delete/i }));

      // mutate()/mutateAsync() calls an unwrapped mutationFn with a second
      // context-object argument, so this checks the first argument
      // directly rather than toHaveBeenCalledWith (React Query v5 calling
      // convention).
      await waitFor(() => expect(adminApi.deleteUser).toHaveBeenCalled());
      expect(vi.mocked(adminApi.deleteUser).mock.calls[0][0]).toBe("desk4");
    });

    it("a failed delete (e.g. the backend's own last-md guard) surfaces a real error in the dialog, not a silent failure", async () => {
      vi.spyOn(adminApi, "deleteUser").mockRejectedValue(new ApiError(400, { error: "Cannot delete the last MD user" }));
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: { md1: usersFixture().md1, md2: usersFixture().md2 } });
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("md2");

      const row = screen.getByText("md2").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /delete/i }));
      await user.type(screen.getByPlaceholderText("md2"), "md2");
      await user.click(screen.getByRole("button", { name: /confirm delete/i }));

      await screen.findByText("Cannot delete the last MD user");
    });
  });
});
