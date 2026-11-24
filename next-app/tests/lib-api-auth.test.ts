import { afterEach, describe, expect, it, vi } from "vitest";
import { refresh } from "@/lib/api/auth";

// lib/api/auth.ts's refresh() builds its own fetch() call (not through
// apiFetch/client.ts) against the cookie-only-authenticated /auth/refresh
// route — it needs the CSRF header attached directly, tested here rather
// than only indirectly via AuthGuard (which mocks refresh() entirely).

describe("refresh() — CSRF header", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.cookie = "csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  });

  it("attaches X-CSRF-Token from the csrf_token cookie", async () => {
    document.cookie = "csrf_token=abc123";
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ accessToken: "t", user: { username: "u", role: "md", name: "U" } }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await refresh();

    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("abc123");
  });

  it("still calls fetch (and returns null on failure) when no csrf cookie is set", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 403 }));
    vi.stubGlobal("fetch", fetchMock);

    const result = await refresh();

    expect(result).toBeNull();
  });
});
