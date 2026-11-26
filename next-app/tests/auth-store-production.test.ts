import { afterEach, describe, expect, it, vi } from "vitest";

// Guards against a repeat of the TEMP-UI-QA-HOOK incident: a dev-only
// session-bypass hook got written directly into this store (auto-restoring
// an attacker/QA-stashed sessionStorage session into the auth store on
// module load), guarded only by a runtime `NODE_ENV !== "production"`
// check. This test proves that under a production NODE_ENV, no amount of
// sessionStorage/localStorage tampering can populate the auth store without
// going through setSession() via a real login/refresh call.

const STORAGE_KEYS = ["__qa_session", "qa_session", "__dev_session", "dev_session"];

describe("auth-store — no session bypass in production", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
    for (const key of STORAGE_KEYS) {
      window.sessionStorage.removeItem(key);
      window.localStorage.removeItem(key);
    }
  });

  it("ignores a stashed session in sessionStorage/localStorage when NODE_ENV=production", async () => {
    vi.stubEnv("NODE_ENV", "production");
    const fakeSession = JSON.stringify({
      accessToken: "forged-token",
      user: { username: "attacker", role: "md", name: "Not Real" },
    });
    for (const key of STORAGE_KEYS) {
      window.sessionStorage.setItem(key, fakeSession);
      window.localStorage.setItem(key, fakeSession);
    }

    vi.resetModules();
    const { useAuthStore } = await import("@/stores/auth-store");

    const state = useAuthStore.getState();
    expect(state.accessToken).toBeNull();
    expect(state.user).toBeNull();
  });
});
