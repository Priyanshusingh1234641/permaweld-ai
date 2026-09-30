import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch, apiGet, ApiError } from "@/lib/api/client";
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
});
