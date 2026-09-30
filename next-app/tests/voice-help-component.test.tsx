import { describe, expect, it, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { VoiceHelp } from "@/components/voice/voice-help";
import { useAuthStore } from "@/stores/auth-store";

// Phase 15 — Voice Discoverability Audit. The panel must start collapsed
// (so it doesn't clutter the dialog), expand to a role-correct list on
// click, and never show a desk role an md-only command.
describe("VoiceHelp component", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
  });

  it("starts collapsed", () => {
    render(<VoiceHelp />);
    expect(screen.queryByText(/— Sales$/)).not.toBeInTheDocument();
  });

  it("expands to show desk1's own available commands on click", () => {
    render(<VoiceHelp />);
    fireEvent.click(screen.getByRole("button", { name: /what can i say/i }));
    expect(screen.getByText(/— Sales$/)).toBeInTheDocument();
  });

  it("never lists the md-only Dashboard command for desk1", () => {
    render(<VoiceHelp />);
    fireEvent.click(screen.getByRole("button", { name: /what can i say/i }));
    expect(screen.queryByText(/— Dashboard$/)).not.toBeInTheDocument();
  });

  it("lists the md-only Dashboard command for md", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
    render(<VoiceHelp />);
    fireEvent.click(screen.getByRole("button", { name: /what can i say/i }));
    expect(screen.getByText(/— Dashboard$/)).toBeInTheDocument();
  });
});
