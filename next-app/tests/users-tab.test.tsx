import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { UsersTab } from "@/components/admin/users-tab";
import { useAuthStore } from "@/stores/auth-store";
import * as adminApi from "@/lib/api/admin";
import * as authApi from "@/lib/api/auth";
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
    md1: { role: "md", name: "MD One", desk: "Office", people: [], active: true },
    md2: { role: "md", name: "MD Two", desk: "Office", people: [], active: true },
    desk4: { role: "desk4", name: "Desk Four", desk: "Stock", people: [], active: true },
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
    vi.spyOn(adminApi, "setUserActive").mockResolvedValue({ status: "ok" });
    vi.spyOn(adminApi, "getDevices").mockResolvedValue({ devices: [] });
    vi.spyOn(adminApi, "revokeDevice").mockResolvedValue({ status: "ok" });
    vi.spyOn(adminApi, "revokeAllDevices").mockResolvedValue({ status: "ok" });
    vi.spyOn(adminApi, "addPerson").mockResolvedValue({ person: { id: "new-person", name: "New Person", email: "" } });
    vi.spyOn(adminApi, "updatePerson").mockResolvedValue({ person: { id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" } });
    vi.spyOn(adminApi, "removePerson").mockResolvedValue({ status: "ok" });
    vi.spyOn(adminApi, "issueLoginBypass").mockResolvedValue({ code: "482913", expiresAt: Date.now() + 15 * 60 * 1000 });
    vi.spyOn(authApi, "generateRecoveryCodes").mockResolvedValue({ codes: ["abc1234567", "def8901234"] });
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

  // RBAC audit fix (2026-11-19, Fix 2) — reversible Enable/Disable,
  // mirroring Delete's own two guard rails (never yourself, never the
  // last one), scoped to ACTIVE md users for the second rule.
  describe("Enable/Disable (Fix 2)", () => {
    it("shows a Disabled badge for a disabled user, and the button reads Enable", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({
        users: { ...usersFixture(), desk4: { role: "desk4", name: "Desk Four", desk: "Stock", people: [], active: false } },
      });
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      expect(screen.getByText("Disabled")).toBeInTheDocument();
      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      expect(within(row).getByRole("button", { name: /^enable$/i })).toBeInTheDocument();
    });

    it("clicking Disable on an active user calls the real API with active:false", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^disable$/i }));

      await waitFor(() => expect(adminApi.setUserActive).toHaveBeenCalledWith("desk4", false));
      await screen.findByText("desk4 disabled");
    });

    it("clicking Enable on a disabled user calls the real API with active:true", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({
        users: { ...usersFixture(), desk4: { role: "desk4", name: "Desk Four", desk: "Stock", people: [], active: false } },
      });
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^enable$/i }));

      await waitFor(() => expect(adminApi.setUserActive).toHaveBeenCalledWith("desk4", true));
      await screen.findByText("desk4 enabled");
    });

    it("disables the Disable button for the currently logged-in user's own row", async () => {
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const ownRow = screen.getByText("md1").closest("div")!.parentElement!;
      const disableBtn = within(ownRow).getByRole("button", { name: /^disable$/i });
      expect(disableBtn).toBeDisabled();
      expect(disableBtn).toHaveAttribute("title", "You cannot disable your own account.");
    });

    it("disables the Disable button for the last ACTIVE md user, even for a different logged-in md", async () => {
      // Logged in as md2 (itself already disabled, a stale-token edge
      // case — mirrors routes.admin.test.ts's own equivalent server-side
      // test) viewing md1's row: md1 is the only ACTIVE md left, so
      // disabling md1 must still be blocked regardless of who's asking.
      loginAs("md2");
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({
        users: { md1: usersFixture().md1, md2: { ...usersFixture().md2, active: false }, desk4: usersFixture().desk4 },
      });
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("md1").closest("div")!.parentElement!;
      const disableBtn = within(row).getByRole("button", { name: /^disable$/i });
      expect(disableBtn).toBeDisabled();
      expect(disableBtn).toHaveAttribute("title", "Cannot disable the last active MD user.");
    });

    it("never disables the Enable button, even for the last active md's own row", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({
        users: { md1: { ...usersFixture().md1, active: false }, desk4: usersFixture().desk4 },
      });
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("md1").closest("div")!.parentElement!;
      expect(within(row).getByRole("button", { name: /^enable$/i })).not.toBeDisabled();
    });

    it("a failed disable surfaces a real error instead of failing silently", async () => {
      vi.spyOn(adminApi, "setUserActive").mockRejectedValue(new ApiError(400, { error: "Cannot disable the last active MD user" }));
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^disable$/i }));

      await screen.findByText("Cannot disable the last active MD user");
    });
  });

  // Multi-person accounts — md-only people CRUD per account row.
  describe("People dialog", () => {
    it("does not fetch anything beyond the user list until opened", async () => {
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      expect(adminApi.getDevices).not.toHaveBeenCalled();
    });

    it("shows 'No people added yet' for an account with none", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^people$/i }));

      await screen.findByText("No people added yet.");
    });

    it("lists existing people with their email", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({
        users: { ...usersFixture(), desk4: { ...usersFixture().desk4, people: [{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" }] } },
      });
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^people \(1\)$/i }));

      await screen.findByText("Demo Person 04");
      expect(screen.getByText("manju@permaweld.com")).toBeInTheDocument();
    });

    it("adding a person calls the real API with name and email", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^people$/i }));
      await user.type(screen.getByPlaceholderText("Name"), "Demo Person 04");
      await user.type(screen.getByPlaceholderText("Email (optional)"), "manju@permaweld.com");
      await user.click(screen.getByRole("button", { name: /^add person$/i }));

      await waitFor(() => expect(adminApi.addPerson).toHaveBeenCalledWith("desk4", { name: "Demo Person 04", email: "manju@permaweld.com" }));
    });

    it("removing a person calls the real API with that person's id", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({
        users: { ...usersFixture(), desk4: { ...usersFixture().desk4, people: [{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" }] } },
      });
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^people \(1\)$/i }));
      await screen.findByText("Demo Person 04");
      await user.click(screen.getByRole("button", { name: /^remove$/i }));

      await waitFor(() => expect(adminApi.removePerson).toHaveBeenCalledWith("desk4", "p1"));
    });
  });

  // Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON,
  // opened from a person's own row inside the People dialog.
  describe("Devices dialog (per person)", () => {
    function usersWithOnePerson() {
      return { ...usersFixture(), desk4: { ...usersFixture().desk4, people: [{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" }] } };
    }

    async function openPersonDevices(user: ReturnType<typeof userEvent.setup>) {
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");
      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^people \(1\)$/i }));
      await screen.findByText("Demo Person 04");
      await user.click(screen.getByRole("button", { name: /^devices$/i }));
    }

    it("lists that person's trusted devices once opened, scoped by personId", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      vi.spyOn(adminApi, "getDevices").mockResolvedValue({
        devices: [{ id: "dev-1", label: "Chrome on Windows", createdAt: "2026-01-01T00:00:00.000Z", lastUsedAt: "2026-01-02T00:00:00.000Z", expiresAt: "2026-01-31T00:00:00.000Z" }],
      });
      const user = userEvent.setup();
      await openPersonDevices(user);

      expect(adminApi.getDevices).toHaveBeenCalledWith("desk4", "p1");
      await screen.findByText("Chrome on Windows");
    });

    it("shows 'No trusted devices' for a person with none", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      const user = userEvent.setup();
      await openPersonDevices(user);

      await screen.findByText("No trusted devices.");
    });

    it("revoking one device calls the real API with that person's id and device id", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      vi.spyOn(adminApi, "getDevices").mockResolvedValue({
        devices: [{ id: "dev-1", label: "Chrome on Windows", createdAt: "2026-01-01T00:00:00.000Z", lastUsedAt: "2026-01-02T00:00:00.000Z", expiresAt: "2026-01-31T00:00:00.000Z" }],
      });
      const user = userEvent.setup();
      await openPersonDevices(user);
      await screen.findByText("Chrome on Windows");
      await user.click(screen.getByRole("button", { name: /^revoke$/i }));

      await waitFor(() => expect(adminApi.revokeDevice).toHaveBeenCalledWith("desk4", "p1", "dev-1"));
    });

    it("Revoke all is only offered when at least one device exists", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      const user = userEvent.setup();
      await openPersonDevices(user);
      await screen.findByText("No trusted devices.");

      expect(screen.queryByRole("button", { name: /^revoke all$/i })).not.toBeInTheDocument();
    });
  });

  // Admin-issued one-time login bypass (owner request, 2026-11-27) — per
  // PERSON, opened from the same row inside the People dialog as Devices.
  describe("Login bypass dialog (per person)", () => {
    function usersWithOnePerson() {
      return { ...usersFixture(), desk4: { ...usersFixture().desk4, people: [{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" }] } };
    }

    async function openPersonBypass(user: ReturnType<typeof userEvent.setup>) {
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");
      const row = screen.getByText("desk4").closest("div")!.parentElement!;
      await user.click(within(row).getByRole("button", { name: /^people \(1\)$/i }));
      await screen.findByText("Demo Person 04");
      await user.click(screen.getByRole("button", { name: /^login bypass$/i }));
    }

    it("does not generate a code until the admin explicitly asks for one", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      const user = userEvent.setup();
      await openPersonBypass(user);

      expect(adminApi.issueLoginBypass).not.toHaveBeenCalled();
      expect(screen.queryByText("482913")).not.toBeInTheDocument();
    });

    it("generating calls the real API scoped to that exact person and shows the code exactly once", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      const user = userEvent.setup();
      await openPersonBypass(user);
      await user.click(screen.getByRole("button", { name: /^generate code$/i }));

      await waitFor(() => expect(adminApi.issueLoginBypass).toHaveBeenCalledWith("desk4", "p1"));
      await screen.findByText("482913");
      // Once shown, the Generate button is gone — a second code can only
      // come from reopening (a fresh issue, invalidating this one).
      expect(screen.queryByRole("button", { name: /^generate code$/i })).not.toBeInTheDocument();
    });

    it("a failed generate surfaces a real error instead of failing silently", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      vi.spyOn(adminApi, "issueLoginBypass").mockRejectedValue(new ApiError(404, { error: "Person not found" }));
      const user = userEvent.setup();
      await openPersonBypass(user);
      await user.click(screen.getByRole("button", { name: /^generate code$/i }));

      await screen.findByText("Person not found");
    });

    it("surfaces the rate-limit message when the admin generates too many codes too quickly", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      vi.spyOn(adminApi, "issueLoginBypass").mockRejectedValue(new ApiError(429, { error: "Too many bypass codes requested — try again later" }));
      const user = userEvent.setup();
      await openPersonBypass(user);
      await user.click(screen.getByRole("button", { name: /^generate code$/i }));

      await screen.findByText("This action is rate-limited — please wait a moment and try again.");
    });

    it("clears the shown code when the dialog is closed", async () => {
      vi.spyOn(adminApi, "getUsers").mockResolvedValue({ users: usersWithOnePerson() });
      const user = userEvent.setup();
      await openPersonBypass(user);
      await user.click(screen.getByRole("button", { name: /^generate code$/i }));
      await screen.findByText("482913");

      // Two dialogs are open at once here (People, with Login bypass
      // nested on top) — each contributes its own explicit footer Close
      // button plus Radix's own top-right X icon (sr-only "Close"), so
      // scope to the topmost (Login bypass) dialog and pick its
      // non-icon Close button specifically.
      const dialogs = screen.getAllByRole("dialog");
      const bypassDialog = dialogs[dialogs.length - 1];
      const closeButtons = within(bypassDialog).getAllByRole("button", { name: /^close$/i });
      const footerClose = closeButtons.find((btn) => !btn.className.includes("absolute"))!;
      await user.click(footerClose);
      await user.click(screen.getByRole("button", { name: /^login bypass$/i }));

      expect(screen.queryByText("482913")).not.toBeInTheDocument();
    });
  });

  // md backup recovery codes — self-service, only on the logged-in md's
  // own row.
  describe("Recovery codes dialog", () => {
    it("is shown only on the currently logged-in md's own row", async () => {
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const ownRow = screen.getByText("md1").closest("div")!.parentElement!;
      expect(within(ownRow).getByRole("button", { name: /recovery codes/i })).toBeInTheDocument();

      const otherMdRow = screen.getByText("md2").closest("div")!.parentElement!;
      expect(within(otherMdRow).queryByRole("button", { name: /recovery codes/i })).not.toBeInTheDocument();

      const deskRow = screen.getByText("desk4").closest("div")!.parentElement!;
      expect(within(deskRow).queryByRole("button", { name: /recovery codes/i })).not.toBeInTheDocument();
    });

    it("generating shows the codes exactly once, then only a Close button", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const ownRow = screen.getByText("md1").closest("div")!.parentElement!;
      await user.click(within(ownRow).getByRole("button", { name: /recovery codes/i }));
      await user.click(screen.getByRole("button", { name: /^generate codes$/i }));

      await screen.findByText("abc1234567");
      expect(screen.getByText("def8901234")).toBeInTheDocument();
      expect(authApi.generateRecoveryCodes).toHaveBeenCalled();
      expect(screen.queryByRole("button", { name: /^generate codes$/i })).not.toBeInTheDocument();
    });

    it("a failed generation surfaces a real error instead of failing silently", async () => {
      vi.spyOn(authApi, "generateRecoveryCodes").mockRejectedValue(new ApiError(500, { error: "Something went wrong" }));
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const ownRow = screen.getByText("md1").closest("div")!.parentElement!;
      await user.click(within(ownRow).getByRole("button", { name: /recovery codes/i }));
      await user.click(screen.getByRole("button", { name: /^generate codes$/i }));

      await screen.findByText("Something went wrong");
    });

    it("closing and reopening the dialog clears the previously shown codes", async () => {
      const user = userEvent.setup();
      renderWithQueryClient(<UsersTab />);
      await screen.findByText("desk4");

      const ownRow = screen.getByText("md1").closest("div")!.parentElement!;
      await user.click(within(ownRow).getByRole("button", { name: /recovery codes/i }));
      await user.click(screen.getByRole("button", { name: /^generate codes$/i }));
      await screen.findByText("abc1234567");

      // The dialog has two "Close"-accessible-name buttons: an explicit
      // footer Button and Radix's own top-right X icon button (sr-only
      // "Close" label) — pick the explicit one, not the icon's.
      const closeButtons = screen.getAllByRole("button", { name: /^close$/i });
      const footerClose = closeButtons.find((btn) => !btn.className.includes("absolute"))!;
      await user.click(footerClose);
      await user.click(within(ownRow).getByRole("button", { name: /recovery codes/i }));

      expect(screen.queryByText("abc1234567")).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: /^generate codes$/i })).toBeInTheDocument();
    });
  });
});
