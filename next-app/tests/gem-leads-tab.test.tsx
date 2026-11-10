import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { GemLeadsTab } from "@/components/tender/gem-leads-tab";
import * as api from "@/lib/api/gem-extension";
import type { GemTenderLead } from "@/types/gem-extension";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension.

function makeLead(overrides: Partial<GemTenderLead> = {}): GemTenderLead {
  return {
    lead_id: "lead-1",
    offer_no: "GEM/2026/B/1001",
    client_name: "Indian Oil Corporation Limited (IOCL)",
    items_summary: "Industrial grease supply",
    link: "https://bidplus.gem.gov.in/showbidDocument/1001",
    category: "Consumables",
    validity: "90 Days",
    captured_by: "desk2",
    captured_at: "2026-11-10T08:00:00Z",
    status: "new",
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("GemLeadsTab", () => {
  it("shows an empty state when there are no leads", async () => {
    vi.spyOn(api, "getGemLeads").mockResolvedValue({ leads: [] });
    renderWithQueryClient(<GemLeadsTab />);
    expect(await screen.findByText("No GeM leads yet")).toBeInTheDocument();
  });

  it("shows a real lead with its link and status", async () => {
    vi.spyOn(api, "getGemLeads").mockResolvedValue({ leads: [makeLead()] });
    renderWithQueryClient(<GemLeadsTab />);
    expect(await screen.findByText("GEM/2026/B/1001")).toBeInTheDocument();
    expect(screen.getByText("Indian Oil Corporation Limited (IOCL)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open on GeM" })).toHaveAttribute("href", "https://bidplus.gem.gov.in/showbidDocument/1001");
  });

  it("marking reviewed calls the API", async () => {
    vi.spyOn(api, "getGemLeads").mockResolvedValue({ leads: [makeLead()] });
    const markSpy = vi.spyOn(api, "markGemLeadReviewed").mockResolvedValue(makeLead({ status: "reviewed" }));

    renderWithQueryClient(<GemLeadsTab />);
    const user = userEvent.setup();
    await screen.findByText("GEM/2026/B/1001");
    await user.click(screen.getByRole("button", { name: "Mark reviewed" }));

    await waitFor(() => expect(markSpy).toHaveBeenCalled());
    expect(markSpy.mock.calls[0][0]).toBe("lead-1");
  });

  it("a reviewed lead has no mark-reviewed button", async () => {
    vi.spyOn(api, "getGemLeads").mockResolvedValue({ leads: [makeLead({ status: "reviewed" })] });
    renderWithQueryClient(<GemLeadsTab />);
    await screen.findByText("GEM/2026/B/1001");
    expect(screen.queryByRole("button", { name: "Mark reviewed" })).not.toBeInTheDocument();
  });
});
