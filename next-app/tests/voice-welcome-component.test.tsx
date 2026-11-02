import { describe, expect, it, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { VoiceWelcome } from "@/components/voice/voice-welcome";
import { useAuthStore } from "@/stores/auth-store";

const SESSION_KEY = "permaweld.voice.welcomedThisSession";

// Smart Features Phase 6 — Welcome Tests (Part 12): greeting frequency.
// Must show ONCE per login/session (sessionStorage-backed), never repeat
// on a fresh mount within the same tab session (simulating route
// navigation/component remount), and must use the real signed-in user's
// name, never a hardcoded one.
describe("VoiceWelcome component — once-per-session banner", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    useAuthStore.setState({
      accessToken: "t",
      user: { username: "raghvendra.s", role: "md", name: "Raghvendra Singh" },
    });
  });

  // MASTER TASK v2, Part A.4/D — "first name only in greetings": the
  // banner now shows just the real user's first name, title-cased, not
  // the full name verbatim (buildWelcomeMessage's own change).
  it("shows the real user's first name on first mount of a fresh session", () => {
    render(<VoiceWelcome />);
    expect(screen.getByText("Welcome back, Raghvendra.")).toBeInTheDocument();
  });

  it("marks the session as welcomed after first mount", () => {
    render(<VoiceWelcome />);
    expect(window.sessionStorage.getItem(SESSION_KEY)).toBe("true");
  });

  it("does not render again on a subsequent mount within the same session (simulates a route navigation remount)", () => {
    const { unmount } = render(<VoiceWelcome />);
    expect(screen.getByText("Welcome back, Raghvendra.")).toBeInTheDocument();
    unmount();

    render(<VoiceWelcome />);
    expect(screen.queryByText("Welcome back, Raghvendra.")).not.toBeInTheDocument();
  });

  it("renders nothing at all if sessionStorage already recorded a welcome (e.g. a page refresh mid-session)", () => {
    window.sessionStorage.setItem(SESSION_KEY, "true");
    const { container } = render(<VoiceWelcome />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows a different real user's own name — never a previously-seen hardcoded name", () => {
    useAuthStore.setState({
      accessToken: "t",
      user: { username: "desk3.user", role: "desk3", name: "Meena Iyer" },
    });
    render(<VoiceWelcome />);
    expect(screen.getByText("Welcome back, Meena.")).toBeInTheDocument();
    expect(screen.queryByText(/raghvendra/i)).not.toBeInTheDocument();
  });

  it("indicates the auto-greeting toggle is off by default, since the toggle defaults off", () => {
    render(<VoiceWelcome />);
    expect(screen.getByText(/voice greeting is off/i)).toBeInTheDocument();
  });
});
