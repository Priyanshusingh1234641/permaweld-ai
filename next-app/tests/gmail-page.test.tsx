import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import GmailPage from "@/app/(dashboard)/gmail/page";
import * as gmailApi from "@/lib/api/gmail";

// Phase 63 — the backend (server/src/routes/gmail.routes.ts's new
// requireOwnRoleOrMd) now rejects any :role other than the caller's own
// (md excepted), closing a real cross-account access bug: previously any
// authenticated desk1/2/3/md user could read/draft-reply as ANY other
// role's connected Gmail account just by changing the :role in the
// request. This page's own role selector must offer only roles the
// request will actually succeed for — a desk user should never even see a
// dropdown option that would silently 403.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function mockGmailApi() {
  vi.spyOn(gmailApi, "getGmailStatus").mockResolvedValue({ connected: false, web_oauth_configured: true });
  vi.spyOn(gmailApi, "getGmailEmails").mockResolvedValue({ emails: [] });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Gmail page — role selector matches the backend's own access control", () => {
  it("a desk1 user sees only their own role, and the selector is disabled", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "u", role: "desk1", name: "Desk1" } });
    mockGmailApi();
    renderWithQueryClient(<GmailPage />);

    const select = (await screen.findByRole("combobox")) as HTMLSelectElement;
    const options = Array.from(select.options).map((o) => o.value);
    expect(options).toEqual(["desk1"]);
    expect(select).toBeDisabled();
  });

  it("an md user sees every role and can switch between them", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "u", role: "md", name: "MD" } });
    mockGmailApi();
    renderWithQueryClient(<GmailPage />);

    const select = (await screen.findByRole("combobox")) as HTMLSelectElement;
    const options = Array.from(select.options).map((o) => o.value);
    expect(options).toEqual(["md", "desk1", "desk2", "desk3"]);
    expect(select).not.toBeDisabled();
  });

  it("never requests another desk's inbox: desk2's only selectable option is desk2's own status call", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "u", role: "desk2", name: "Desk2" } });
    const statusSpy = vi.spyOn(gmailApi, "getGmailStatus").mockResolvedValue({ connected: false, web_oauth_configured: true });
    vi.spyOn(gmailApi, "getGmailEmails").mockResolvedValue({ emails: [] });
    renderWithQueryClient(<GmailPage />);

    await screen.findByRole("combobox");
    expect(statusSpy).toHaveBeenCalledWith("desk2");
    expect(statusSpy).not.toHaveBeenCalledWith("md");
    expect(statusSpy).not.toHaveBeenCalledWith("desk1");
    expect(statusSpy).not.toHaveBeenCalledWith("desk3");
  });
});
