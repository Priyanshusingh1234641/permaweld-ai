import { describe, expect, it, vi } from "vitest";
import axios from "axios";
import { errorHandler } from "../src/middleware/errorHandler";

// Phase 43 — secret-leakage regression test. Found via the Phase 43 log
// audit: console.error(err) on the raw error object leaked the
// x-internal-secret header (used for Express<->FastAPI auth) whenever any
// pyClient (Axios) call failed — including the new /api/ai/chat route.
// Reproduced with a real Axios error against an unreachable host (no real
// network dependency, no real secret used).

function fakeRes() {
  const res: any = {};
  res.status = vi.fn().mockReturnValue(res);
  res.json = vi.fn().mockReturnValue(res);
  return res;
}

describe("errorHandler — never logs the raw error object", () => {
  it("does not leak a secret header value present on an Axios error", async () => {
    const client = axios.create({ baseURL: "http://127.0.0.1:1", headers: { "x-internal-secret": "TOP-SECRET-TEST-VALUE" }, timeout: 300 });
    let axiosError: unknown;
    try {
      await client.get("/nope");
    } catch (err) {
      axiosError = err;
    }
    expect(axiosError).toBeDefined();

    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    errorHandler(axiosError, {} as any, res, vi.fn());

    const loggedText = spy.mock.calls.map((call) => call.map(String).join(" ")).join("\n");
    expect(loggedText).not.toContain("TOP-SECRET-TEST-VALUE");
    spy.mockRestore();
  });

  it("still returns a 500 with a safe error message", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    errorHandler(new Error("something failed"), {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(500);
    expect(res.json).toHaveBeenCalledWith({ error: "something failed" });
    spy.mockRestore();
  });

  it("handles a non-Error thrown value without crashing", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    errorHandler("a raw string throw", {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(500);
    expect(res.json).toHaveBeenCalledWith({ error: "Internal server error" });
    spy.mockRestore();
  });
});

// Phase 57 — real defect found while verifying the Daily Business Report's
// opening-balance overwrite protection (Section 2) live: every route in
// this codebase using the standard `catch (err) { next(err); }` pattern
// (confirmed via grep — this is literally every route, including the
// pre-existing Phase 36A recommendation-outcome 409 flow) was silently
// flattening a real FastAPI 4xx (403/404/409/400, each carrying a real
// HTTPException `detail`) into an opaque 500 — because errorHandler()
// never looked at `err.response.status`. Invisible until now because the
// one existing frontend test asserting 409-handling
// (learning-intelligence-page.test.tsx) only ever mocked the API client
// directly, never exercising this real Express error-handling path live.
describe("errorHandler — forwards a real FastAPI 4xx status and detail (Phase 57 fix)", () => {
  function makeAxiosLikeError(status: number, data: unknown, message = "Request failed") {
    const err: any = new Error(message);
    err.response = { status, data };
    return err;
  }

  it("forwards a real 409 conflict with FastAPI's own detail message", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    const err = makeAxiosLikeError(409, { detail: "An existing, verified opening balance record already exists." });
    errorHandler(err, {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(409);
    expect(res.json).toHaveBeenCalledWith({ error: "An existing, verified opening balance record already exists." });
    spy.mockRestore();
  });

  it("forwards a real 403 RBAC rejection", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    const err = makeAxiosLikeError(403, { detail: "role 'desk1' is not authorized to send the daily business report (md only)" });
    errorHandler(err, {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(403);
    expect(res.json).toHaveBeenCalledWith({ error: "role 'desk1' is not authorized to send the daily business report (md only)" });
    spy.mockRestore();
  });

  it("falls back to the raw error message when the FastAPI body has no detail/error field", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    const err = makeAxiosLikeError(400, { unexpected_shape: true }, "Request failed with status code 400");
    errorHandler(err, {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(400);
    expect(res.json).toHaveBeenCalledWith({ error: "Request failed with status code 400" });
    spy.mockRestore();
  });

  it("never forwards a 5xx as if it were a client error — still reports the genuine 500 path", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    const err = makeAxiosLikeError(502, { detail: "Bad gateway" }, "Request failed with status code 502");
    errorHandler(err, {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(500);
    spy.mockRestore();
  });

  it("a real ECONNREFUSED-style Axios error (no .response at all) still falls through to 500 exactly as before", async () => {
    const client = axios.create({ baseURL: "http://127.0.0.1:1", timeout: 300 });
    let axiosError: unknown;
    try {
      await client.get("/nope");
    } catch (err) {
      axiosError = err;
    }
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const res = fakeRes();
    errorHandler(axiosError, {} as any, res, vi.fn());

    expect(res.status).toHaveBeenCalledWith(500);
    spy.mockRestore();
  });
});
