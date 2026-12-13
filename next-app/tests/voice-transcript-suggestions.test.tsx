import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { VoiceTranscript } from "@/components/voice/voice-transcript";
import type { Role } from "@/types/auth";

// Phase 16, Part 6 — role-aware failure-state voice suggestions. Before
// this fix, an unrecognized command always showed the same 5 hardcoded
// phrases (a static array formerly exported from lib/voice/command-
// matcher.ts as SUGGESTED_COMMANDS, deleted in Phase 17 once confirmed
// unused elsewhere) regardless of role — a desk4 (Stock-only) user could
// be told to try "Show Outstanding," which they cannot access. Suggestions
// must now come from getAvailableVoiceIntents(role), the same role-filtering helper Phase
// 15's proactive "What can I say?" panel uses, and must never include a
// `kind: "blocked"` demonstration intent.
describe("VoiceTranscript — role-aware suggestions on an unrecognized command", () => {
  it("shows desk1 a Sales-related suggestion, never the md-only Dashboard command", () => {
    render(<VoiceTranscript state="unknown" transcript="asdf" lastResult={null} role={"desk1" as Role} />);
    // getAllByText, not getByText: desk1's real permitted intents now
    // include more than one Sales-related suggestion ("Open Sales" and
    // "Open Sales Intelligence"), so the singular getter throws
    // "found multiple elements" before it can assert anything. The test
    // only ever cared that AT LEAST ONE appears. Pre-existing failure,
    // fixed 2026-12-13 while working nearby.
    expect(screen.getAllByText(/sales/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/^"Dashboard"$|Open Dashboard/i)).not.toBeInTheDocument();
  });

  it("never suggests a blocked command (e.g. payment, invoice, Tally write) to any role", () => {
    render(<VoiceTranscript state="unknown" transcript="asdf" lastResult={null} role={"md" as Role} />);
    expect(screen.queryByText(/pay the invoice|send email|tally write/i)).not.toBeInTheDocument();
  });

  it("desk4 (Stock-only) never sees Outstanding suggested", () => {
    render(<VoiceTranscript state="unknown" transcript="asdf" lastResult={null} role={"desk4" as Role} />);
    expect(screen.queryByText(/outstanding/i)).not.toBeInTheDocument();
  });

  it("renders no 'Try one of these' section when no role is known (nothing to suggest)", () => {
    render(<VoiceTranscript state="unknown" transcript="asdf" lastResult={null} />);
    expect(screen.queryByText(/try one of these/i)).not.toBeInTheDocument();
  });

  it("does not show suggestions outside the 'unknown' state", () => {
    render(<VoiceTranscript state="idle" transcript="" lastResult={null} role={"md" as Role} />);
    expect(screen.queryByText(/try one of these/i)).not.toBeInTheDocument();
  });
});
