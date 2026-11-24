import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch, apiGet, ApiError, getCsrfHeaders, getCsrfToken } from "@/lib/api/client";
import { useAuthStore } from "@/stores/auth-store";

describe("apiFetch", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: null, user: null });
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("attaches the bearer token from the auth store when present", async () => {
    useAuthStore.getState().setSession("tok-123", { username: "u", role: "md", name: "U" });
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiFetch("/api/agent-core/operations/health");

    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Headers).get("Authorization")).toBe("Bearer tok-123");
  });

  it("retries once via refresh on a 401, then succeeds with the new token", async () => {
    useAuthStore.getState().setSession("stale-token", { username: "u", role: "md", name: "U" });
    const fetchMock = vi
      .fn()
      // first call to the target endpoint -> 401
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      // refresh call -> succeeds with a new token
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ accessToken: "fresh-token", user: { username: "u", role: "md", name: "U" } }), { status: 200 })
      )
      // retried target call -> succeeds
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const res = await apiFetch("/api/agent-core/operations/health");

    expect(res.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(useAuthStore.getState().accessToken).toBe("fresh-token");
  });

  it("clears the session when refresh also fails", async () => {
    useAuthStore.getState().setSession("stale-token", { username: "u", role: "md", name: "U" });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      .mockResolvedValueOnce(new Response(null, { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiFetch("/api/agent-core/operations/health");

    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().accessToken).toBeNull();
  });

  it("apiGet throws a typed ApiError with the status and body on failure", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Role is not permitted" }), { status: 403 })));

    let caught: unknown;
    try {
      await apiGet("/api/agent-core/operations/health");
    } catch (err) {
      caught = err;
    }

    expect(caught).toBeInstanceOf(ApiError);
    expect((caught as ApiError).status).toBe(403);
    expect((caught as ApiError).body).toEqual({ detail: "Role is not permitted" });
  });

  // RBAC audit fix (2026-11-19, Fix 5) — apiGet's new opt-in `timeoutMs`.
  describe("apiGet timeoutMs (Fix 5)", () => {
    it("passes no AbortSignal at all when timeoutMs is omitted — every pre-existing caller's behavior is unchanged", async () => {
      const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
      vi.stubGlobal("fetch", fetchMock);

      await apiGet("/api/forecasting/revenue");

      const [, init] = fetchMock.mock.calls[0];
      expect((init as RequestInit).signal).toBeUndefined();
    });

    it("attaches a real AbortSignal when timeoutMs is given", async () => {
      const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
      vi.stubGlobal("fetch", fetchMock);

      await apiGet("/api/forecasting/ai-summary", { timeoutMs: 90_000 });

      const [, init] = fetchMock.mock.calls[0];
      expect((init as RequestInit).signal).toBeInstanceOf(AbortSignal);
    });

    it("a request that outlives timeoutMs rejects — the caller's own try/catch sees a real failure, not an infinite hang", async () => {
      vi.stubGlobal(
        "fetch",
        vi.fn((_url: string, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener("abort", () => reject(new DOMException("The operation was aborted.", "AbortError")));
          })
        )
      );

      await expect(apiGet("/api/forecasting/ai-summary", { timeoutMs: 5 })).rejects.toThrow();
    });
  });

  // CSRF (server/src/middleware/csrf.ts) — double-submit cookie read
  // client-side and echoed back only on the two cookie-only-authenticated
  // routes.
  describe("CSRF token handling", () => {
    afterEach(() => {
      document.cookie = "csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
    });

    it("getCsrfToken reads the csrf_token cookie", () => {
      document.cookie = "csrf_token=abc123";
      expect(getCsrfToken()).toBe("abc123");
    });

    it("getCsrfToken returns null when no cookie is set", () => {
      expect(getCsrfToken()).toBeNull();
    });

    it("getCsrfHeaders is empty when there is no csrf cookie", () => {
      expect(getCsrfHeaders()).toEqual({});
    });

    it("getCsrfHeaders includes X-CSRF-Token when the cookie is set", () => {
      document.cookie = "csrf_token=abc123";
      expect(getCsrfHeaders()).toEqual({ "X-CSRF-Token": "abc123" });
    });

    it("apiFetch attaches X-CSRF-Token on /api/auth/logout", async () => {
      document.cookie = "csrf_token=abc123";
      const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
      vi.stubGlobal("fetch", fetchMock);

      await apiFetch("/api/auth/logout", { method: "POST" });

      const [, init] = fetchMock.mock.calls[0];
      expect((init.headers as Headers).get("X-CSRF-Token")).toBe("abc123");
    });

    it("apiFetch does NOT attach X-CSRF-Token on an unrelated route", async () => {
      document.cookie = "csrf_token=abc123";
      const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
      vi.stubGlobal("fetch", fetchMock);

      await apiFetch("/api/agent-core/operations/health");

      const [, init] = fetchMock.mock.calls[0];
      expect((init.headers as Headers).get("X-CSRF-Token")).toBeNull();
    });
  });
});
