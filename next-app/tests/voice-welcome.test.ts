import { describe, expect, it, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";
import { buildWelcomeMessage, useVoiceWelcome } from "@/hooks/use-voice-welcome";
import { useAuthStore } from "@/stores/auth-store";

// Smart Features Phase 6 — Welcome Tests (Part 12). The greeting must use
// only the real authenticated user's own `name` field — never a hardcoded
// name (not "Raghvendra", not "MD", not any specific user) — and must fall
// back honestly when no user/name is available, never guessing one.
describe("buildWelcomeMessage — no hardcoded names", () => {
  // MASTER TASK v2, Part A.4/D — "first name only in greetings": the
  // message now uses just the real user's first name, title-cased (same
  // rule /dashboard's own greeting uses), not the full name verbatim.
  it("uses the real user's first name, title-cased", () => {
    expect(buildWelcomeMessage("Raghvendra Singh")).toBe("Welcome back, Raghvendra.");
    expect(buildWelcomeMessage("PRIYA SHARMA")).toBe("Welcome back, Priya.");
  });

  it("trims incidental whitespace from the real name rather than altering identity", () => {
    expect(buildWelcomeMessage("  Amit Kumar  ")).toBe("Welcome back, Amit.");
  });

  it("falls back to a plain, name-free greeting when no name is available — never guesses one", () => {
    expect(buildWelcomeMessage(undefined)).toBe("Welcome back.");
    expect(buildWelcomeMessage(null)).toBe("Welcome back.");
    expect(buildWelcomeMessage("")).toBe("Welcome back.");
    expect(buildWelcomeMessage("   ")).toBe("Welcome back.");
  });

  it("never contains a specific hardcoded name for a name it was not given", () => {
    const message = buildWelcomeMessage(undefined);
    expect(message).not.toMatch(/raghvendra/i);
    expect(message).not.toMatch(/\bmd\b/i);
  });
});

describe("useVoiceWelcome — reads the real session, side-effect-free", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: null, user: null });
    window.localStorage.clear();
  });

  it("builds the message from the real logged-in user's first name, not a hardcoded one", () => {
    useAuthStore.getState().setSession("t", { username: "raghvendra.s", role: "md", name: "Raghvendra Singh" });
    const { result } = renderHook(() => useVoiceWelcome());
    expect(result.current.message).toBe("Welcome back, Raghvendra.");
    expect(result.current.userAvailable).toBe(true);
  });

  it("reflects a different real user's own name — proves nothing is hardcoded", () => {
    useAuthStore.getState().setSession("t", { username: "desk1.user", role: "desk1", name: "Suresh Patel" });
    const { result } = renderHook(() => useVoiceWelcome());
    expect(result.current.message).toBe("Welcome back, Suresh.");
  });

  it("reports userAvailable false and a name-free message when nobody is signed in", () => {
    const { result } = renderHook(() => useVoiceWelcome());
    expect(result.current.userAvailable).toBe(false);
    expect(result.current.message).toBe("Welcome back.");
  });

  it("autoGreetingEnabled defaults to off (must not force an unrequested audio greeting)", () => {
    const { result } = renderHook(() => useVoiceWelcome());
    expect(result.current.autoGreetingEnabled).toBe(false);
  });

  it("the auto-greeting toggle is user-controlled and persists via localStorage", () => {
    const { result } = renderHook(() => useVoiceWelcome());
    result.current.setAutoGreetingEnabled(true);
    expect(window.localStorage.getItem("permaweld.voice.autoGreetingEnabled")).toBe("true");
  });
});
