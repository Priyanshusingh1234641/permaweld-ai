import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { BusinessReportDigestContent } from "@/app/(dashboard)/business-report-digest/page";
import { useAuthStore } from "@/stores/auth-store";
import * as digestApi from "@/lib/api/business-report-digest";
import type { BusinessReportDigest, OutboxListResponse } from "@/types/business-report-digest";

// MASTER TASK v3, Part 6 — GATE 4 deliverable: the digest preview +
// rendered email + TEST MODE outbox page.

function makeDigest(overrides: Partial<BusinessReportDigest> = {}): BusinessReportDigest {
  return {
    status: "OK",
    report: { generated_by: "x", sections: { sales: ["Today's sales: Rs 50,000."], kal_ke_3_kaam: ["Review X — HIGH risk."] } },
    generated_at: "2026-10-09T13:30:00+00:00",
    subject: "Permaweld Daily Business Report — 2026-10-09",
    body_text: "SALES\n- Today's sales: Rs 50,000.\n",
    ...overrides,
  };
}

function makeOutbox(records: OutboxListResponse["records"] = []): OutboxListResponse {
  return { status: "OK", records };
}

describe("BusinessReportDigestPage", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD User" } });
    vi.spyOn(digestApi, "getTestOutbox").mockResolvedValue(makeOutbox());
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders real sections and the rendered email body", async () => {
    vi.spyOn(digestApi, "getBusinessReportDigestPreview").mockResolvedValue(makeDigest());
    renderWithQueryClient(<BusinessReportDigestContent />);
    expect(await screen.findByText("Today's sales: Rs 50,000.")).toBeInTheDocument();
    expect(screen.getByText("Review X — HIGH risk.")).toBeInTheDocument();
    expect(screen.getByText(/Permaweld Daily Business Report/)).toBeInTheDocument();
  });

  it("omits an empty section entirely, never renders an empty heading", async () => {
    vi.spyOn(digestApi, "getBusinessReportDigestPreview").mockResolvedValue(
      makeDigest({ report: { generated_by: "x", sections: { sales: ["Today's sales: Rs 1."], collections: [] } } })
    );
    renderWithQueryClient(<BusinessReportDigestContent />);
    await screen.findByText("Today's sales: Rs 1.");
    expect(screen.queryByText("Collections")).not.toBeInTheDocument();
  });

  it("queueing a test send shows the real outbox id, never a fabricated confirmation", async () => {
    vi.spyOn(digestApi, "getBusinessReportDigestPreview").mockResolvedValue(makeDigest());
    vi.spyOn(digestApi, "queueBusinessReportTestSend").mockResolvedValue({ status: "OK", outbox_id: "abc123", queued_at: "x" });
    renderWithQueryClient(<BusinessReportDigestContent />);
    await screen.findByText("Today's sales: Rs 50,000.");

    const user = userEvent.setup();
    await user.click(screen.getByText("Queue test send (TEST MODE)"));

    await waitFor(() => expect(screen.getByText(/id abc123/)).toBeInTheDocument());
  });

  it("shows real queued outbox records, all marked TEST MODE", async () => {
    vi.spyOn(digestApi, "getBusinessReportDigestPreview").mockResolvedValue(makeDigest());
    vi.spyOn(digestApi, "getTestOutbox").mockResolvedValue(
      makeOutbox([
        {
          id: "x1",
          queued_at: "2026-10-09T13:30:00+00:00",
          channel: "email",
          to: ["md", "desk4"],
          subject: "[Permaweld Stock Alert] OMEGA 77",
          body: "...",
          attachment_name: null,
          source: "smart_stock_calculator",
          mode: "TEST_MODE",
        },
      ])
    );
    renderWithQueryClient(<BusinessReportDigestContent />);
    expect(await screen.findByText("[Permaweld Stock Alert] OMEGA 77")).toBeInTheDocument();
    expect(screen.getByText(/email to md, desk4/)).toBeInTheDocument();
  });

  it("an empty outbox shows an honest empty state", async () => {
    vi.spyOn(digestApi, "getBusinessReportDigestPreview").mockResolvedValue(makeDigest());
    renderWithQueryClient(<BusinessReportDigestContent />);
    expect(await screen.findByText("Outbox is empty")).toBeInTheDocument();
  });
});
