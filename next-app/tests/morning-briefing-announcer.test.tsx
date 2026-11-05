import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { MorningBriefingAnnouncer } from "@/components/voice/morning-briefing-announcer";
import { useAuthStore } from "@/stores/auth-store";
import * as morningBriefingApi from "@/lib/api/morning-briefing";
import type { MorningBriefing } from "@/types/morning-briefing";

const STORAGE_KEY = "permaweld.morningBriefing.announcedForDate";

function makeBriefing(overrides: Partial<MorningBriefing> = {}): MorningBriefing {
  return {
    status: "OK",
    date: "2026-10-09",
    spoken_text: "Good morning. Today's sales: Rs 50,000.",
    sections: {},
    generated_at: "2026-10-09T08:30:00+05:30",
    ...overrides,
  };
}

// MASTER TASK v3, Part 6 — MD Morning Briefing announcer. Must show and
// speak ONCE per real calendar date (localStorage-backed, survives a full
// reload — unlike VoiceWelcome's once-per-session rule), never fabricate
// content, and never fetch/speak for a non-md role.
describe("MorningBriefingAnnouncer", () => {
  beforeEach(() => {
    window.localStorage.clear();
    useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD User" } });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows today's real spoken text on first mount for a new date", async () => {
    vi.spyOn(morningBriefingApi, "getTodaysMorningBriefing").mockResolvedValue(makeBriefing());
    renderWithQueryClient(<MorningBriefingAnnouncer />);
    expect(await screen.findByText("Good morning. Today's sales: Rs 50,000.")).toBeInTheDocument();
  });

  it("marks the real date as announced in localStorage", async () => {
    vi.spyOn(morningBriefingApi, "getTodaysMorningBriefing").mockResolvedValue(makeBriefing());
    renderWithQueryClient(<MorningBriefingAnnouncer />);
    await screen.findByText(/Good morning/);
    await waitFor(() => expect(window.localStorage.getItem(STORAGE_KEY)).toBe("2026-10-09"));
  });

  it("does not render again on a later mount for the SAME date (e.g. a full page reload)", async () => {
    window.localStorage.setItem(STORAGE_KEY, "2026-10-09");
    vi.spyOn(morningBriefingApi, "getTodaysMorningBriefing").mockResolvedValue(makeBriefing());
    renderWithQueryClient(<MorningBriefingAnnouncer />);
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByText(/Good morning/)).not.toBeInTheDocument();
  });

  it("announces again for a genuinely NEW date, even if yesterday was already announced", async () => {
    window.localStorage.setItem(STORAGE_KEY, "2026-10-08");
    vi.spyOn(morningBriefingApi, "getTodaysMorningBriefing").mockResolvedValue(makeBriefing({ date: "2026-10-09" }));
    renderWithQueryClient(<MorningBriefingAnnouncer />);
    expect(await screen.findByText(/Good morning/)).toBeInTheDocument();
  });

  it("never fetches for a non-md role", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk1" } });
    const spy = vi.spyOn(morningBriefingApi, "getTodaysMorningBriefing").mockResolvedValue(makeBriefing());
    renderWithQueryClient(<MorningBriefingAnnouncer />);
    await new Promise((r) => setTimeout(r, 50));
    expect(spy).not.toHaveBeenCalled();
  });

  it("dismiss button hides the banner", async () => {
    vi.spyOn(morningBriefingApi, "getTodaysMorningBriefing").mockResolvedValue(makeBriefing());
    renderWithQueryClient(<MorningBriefingAnnouncer />);
    await screen.findByText(/Good morning/);
    const user = userEvent.setup();
    await user.click(screen.getByLabelText("Dismiss morning briefing"));
    expect(screen.queryByText(/Good morning/)).not.toBeInTheDocument();
  });
});
