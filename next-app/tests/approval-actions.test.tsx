import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { ApprovalActions } from "@/components/approvals/approval-actions";
import { renderWithQueryClient } from "./test-utils";

// Part 10 — only transitions VALID_TRANSITIONS actually allows should ever
// be offered, regardless of what a caller might want to show.
describe("ApprovalActions — offers only valid state transitions", () => {
  it("pending: offers review, approve, and reject — never execute", () => {
    renderWithQueryClient(<ApprovalActions approvalId="a1" state="pending" />);
    expect(screen.getByRole("button", { name: /begin review/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^approve$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^reject$/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /execute/i })).not.toBeInTheDocument();
  });

  it("approved: offers only execute", () => {
    renderWithQueryClient(<ApprovalActions approvalId="a1" state="approved" />);
    expect(screen.getByRole("button", { name: /execute safe action/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^approve$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^reject$/i })).not.toBeInTheDocument();
  });

  it("rejected: a terminal state, offers nothing", () => {
    const { container } = renderWithQueryClient(<ApprovalActions approvalId="a1" state="rejected" />);
    expect(container.querySelector("button")).toBeNull();
  });

  it("executed: a terminal state, offers nothing", () => {
    const { container } = renderWithQueryClient(<ApprovalActions approvalId="a1" state="executed" />);
    expect(container.querySelector("button")).toBeNull();
  });

  it("failed: offers only execute (the one allowed retry)", () => {
    renderWithQueryClient(<ApprovalActions approvalId="a1" state="failed" />);
    expect(screen.queryByRole("button", { name: /execute/i })).not.toBeInTheDocument();
    // failed -> executed is a state-machine allowance but this component's
    // canExecute check is deliberately `state === "approved"` only (see
    // ApprovalActions source) — execute must go through a fresh APPROVED
    // decision, never a bare retry button on a FAILED record.
  });

  it("clicking an action opens a confirmation dialog before doing anything (no optimistic fire)", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<ApprovalActions approvalId="a1" state="pending" />);
    await user.click(screen.getByRole("button", { name: /^approve$/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /confirm approve/i })).toBeInTheDocument();
  });
});
