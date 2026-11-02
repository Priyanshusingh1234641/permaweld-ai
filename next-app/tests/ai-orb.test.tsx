import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { AiOrb, type AiOrbState } from "@/components/voice/ai-orb";

// JARVIS Workspace upgrade — the cinematic orb redesign. These tests
// check the TRUTHFUL contract (state -> correct accessible label, and
// which visual layers a given state actually renders) — never the exact
// pixel/animation output, which only a real browser can confirm (see the
// project's final report for this phase's manual-verification checklist).

describe("AiOrb — state truthfulness", () => {
  const STATES: { state: AiOrbState; label: string }[] = [
    { state: "stopped", label: "Idle" },
    { state: "listening", label: "Listening" },
    { state: "processing", label: "Thinking" },
    { state: "speaking", label: "Speaking" },
    { state: "muted", label: "Muted" },
    { state: "reconnecting", label: "Reconnecting" },
    { state: "offline", label: "Offline" },
  ];

  it.each(STATES)("exposes the exact pre-existing accessible label contract for state=$state", ({ state, label }) => {
    render(<AiOrb state={state} />);
    expect(screen.getByRole("status", { name: `Permaweld AI: ${label}` })).toBeInTheDocument();
  });

  it("never claims a 'live' state (listening/processing/speaking/reconnecting) when actually offline", () => {
    render(<AiOrb state="offline" />);
    expect(screen.queryByText("Listening")).not.toBeInTheDocument();
    expect(screen.queryByText("Speaking")).not.toBeInTheDocument();
  });

  it("the small variant omits the text label (used inline, e.g. the floating mic button) but keeps the accessible name", () => {
    render(<AiOrb state="listening" size="sm" />);
    expect(screen.queryByText("Listening")).not.toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Permaweld AI: Listening" })).toBeInTheDocument();
  });

  // MASTER TASK v2, Part D.5 — the decorative-only outer dashed ring,
  // inset rotating ring, and drifting-particle layers were removed
  // (the reference's own orb is a plain glossy sphere with one soft
  // ring, no particles in any state) — the real remaining signal
  // between idle and an active state is the one kept ring's opacity
  // (invisible at true idle, matching the reference's idle frame; a
  // real colored ring, pulsing, once actually active).
  it("the primary ring is invisible (opacity-0) at true idle, and a real pulsing ring once active — no particle layer exists in any state", () => {
    const { container: idleContainer } = render(<AiOrb state="stopped" />);
    const { container: listeningContainer } = render(<AiOrb state="listening" />);
    expect(idleContainer.querySelectorAll(".motion-safe\\:animate-orb-particle-drift").length).toBe(0);
    expect(listeningContainer.querySelectorAll(".motion-safe\\:animate-orb-particle-drift").length).toBe(0);
    expect(idleContainer.querySelector(".opacity-0")).toBeTruthy();
    expect(listeningContainer.querySelectorAll(".motion-safe\\:animate-pulse").length).toBeGreaterThan(0);
  });

  it("offline state renders with no particles and no active ring animation", () => {
    const { container } = render(<AiOrb state="offline" />);
    expect(container.querySelectorAll(".motion-safe\\:animate-orb-particle-drift").length).toBe(0);
    expect(container.querySelectorAll(".motion-safe\\:animate-pulse").length).toBe(0);
  });
});

// Mic-activation fix — `onActivate` is new and strictly additive: every
// test above calls <AiOrb state={...} /> with no onActivate and keeps
// passing unchanged (the non-interactive role="status" contract is
// untouched). These tests cover the NEW opt-in interactive contract only.
describe("AiOrb — interactive mode (onActivate provided)", () => {
  it("renders as a real, labeled button instead of a status div when onActivate is provided", () => {
    render(<AiOrb state="stopped" onActivate={() => {}} />);
    expect(screen.getByRole("button", { name: /Permaweld AI: Idle/ })).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("clicking the button while idle (stopped) calls onActivate exactly once", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const onActivate = vi.fn();
    render(<AiOrb state="stopped" onActivate={onActivate} />);
    await user.click(screen.getByRole("button", { name: /Permaweld AI: Idle/ }));
    expect(onActivate).toHaveBeenCalledTimes(1);
  });

  it("is keyboard-activatable: Tab to focus, Enter to activate — real <button> semantics, no hand-rolled key handling", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const onActivate = vi.fn();
    render(<AiOrb state="stopped" onActivate={onActivate} />);
    await user.tab();
    expect(screen.getByRole("button", { name: /Permaweld AI: Idle/ })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onActivate).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["listening", "Permaweld AI: Listening"],
    ["processing", "Permaweld AI: Thinking"],
    ["speaking", "Permaweld AI: Speaking"],
    ["muted", "Permaweld AI: Muted"],
    ["reconnecting", "Permaweld AI: Reconnecting"],
    ["offline", "Permaweld AI: Offline"],
  ] as const)("is natively disabled and never calls onActivate while state=%s (not idle)", async (state, label) => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const onActivate = vi.fn();
    render(<AiOrb state={state} onActivate={onActivate} />);
    const button = screen.getByRole("button", { name: label });
    expect(button).toBeDisabled();
    await user.click(button); // a disabled real <button> ignores this natively
    expect(onActivate).not.toHaveBeenCalled();
  });

  it("has visible focus styling (focus-visible ring classes), not just a default browser outline", () => {
    render(<AiOrb state="stopped" onActivate={() => {}} />);
    const button = screen.getByRole("button", { name: /Permaweld AI: Idle/ });
    expect(button.className).toMatch(/focus-visible:ring-2/);
  });
});
