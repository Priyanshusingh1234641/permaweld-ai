import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { AuditLogTab } from "@/components/settings/audit-log-tab";
import * as api from "@/lib/api/audit-log";

// MASTER TASK v4, Phase 7 — hash-chained audit log viewer.

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AuditLogTab", () => {
  it("shows chain intact for a valid chain", async () => {
    vi.spyOn(api, "verifyAuditLogChain").mockResolvedValue({ valid: true, total_entries: 2, broken_at_seq: null, reason: null });
    vi.spyOn(api, "getAuditLogEntries").mockResolvedValue({ entries: [], total_entries: 0 });
    renderWithQueryClient(<AuditLogTab />);
    expect(await screen.findByText("Chain intact")).toBeInTheDocument();
  });

  it("shows chain broken with the real break location for a tampered chain", async () => {
    vi.spyOn(api, "verifyAuditLogChain").mockResolvedValue({
      valid: false,
      total_entries: 3,
      broken_at_seq: 1,
      reason: "entry_hash does not match this entry's own recomputed hash — content was altered",
    });
    vi.spyOn(api, "getAuditLogEntries").mockResolvedValue({ entries: [], total_entries: 0 });
    renderWithQueryClient(<AuditLogTab />);
    expect(await screen.findByText("Chain broken")).toBeInTheDocument();
    expect(screen.getByText(/break at seq 1/)).toBeInTheDocument();
  });

  it("shows an empty state when there are no entries", async () => {
    vi.spyOn(api, "verifyAuditLogChain").mockResolvedValue({ valid: true, total_entries: 0, broken_at_seq: null, reason: null });
    vi.spyOn(api, "getAuditLogEntries").mockResolvedValue({ entries: [], total_entries: 0 });
    renderWithQueryClient(<AuditLogTab />);
    expect(await screen.findByText("No audit entries yet")).toBeInTheDocument();
  });

  it("shows a real entry with its actor, action, and reason", async () => {
    vi.spyOn(api, "verifyAuditLogChain").mockResolvedValue({ valid: true, total_entries: 1, broken_at_seq: null, reason: null });
    vi.spyOn(api, "getAuditLogEntries").mockResolvedValue({
      entries: [
        {
          seq: 0,
          timestamp: "2026-11-10T08:00:00Z",
          actor: "md_user",
          action: "rfq.rejected",
          details: { item_id: "d1", reason: "wrong pricing" },
          prev_hash: "0".repeat(64),
          entry_hash: "a".repeat(64),
        },
      ],
      total_entries: 1,
    });
    renderWithQueryClient(<AuditLogTab />);
    expect(await screen.findByText("rfq.rejected")).toBeInTheDocument();
    expect(screen.getByText(/by md_user/)).toBeInTheDocument();
    expect(screen.getByText(/wrong pricing/)).toBeInTheDocument();
  });
});
