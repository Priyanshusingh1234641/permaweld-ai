import axios from "axios";
import { env } from "../config/env";

const client = axios.create({
  baseURL: env.fastapiUrl,
  // AI-backed endpoints (predictions, search, Tally/CA chat) can genuinely take
  // longer than a typical API call — give Claude room to respond.
  timeout: 60000,
  headers: { "x-internal-secret": env.fastapiSharedSecret },
});

async function withRetry<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (err: any) {
    if (err.code === "ECONNREFUSED") {
      await new Promise((r) => setTimeout(r, 300));
      return await fn();
    }
    throw err;
  }
}

export const pyClient = {
  get: <T = any>(url: string, params?: Record<string, unknown>) =>
    withRetry(() => client.get<T>(url, { params }).then((r) => r.data)),
  // MASTER TASK v3, Part 2 — optional per-call timeout override, additive
  // (every existing caller that omits it keeps the exact same 60s
  // default). Added for tallyIngestionScheduler.ts's own call, which now
  // runs both the summary AND line-item-detail Tally ingestion passes in
  // one request — more real entity fetches than the 60s default was ever
  // sized for, even with Part 2's own incremental-window fix keeping each
  // individual fetch small. A generic knob, not a one-off special case,
  // so any future caller with a similarly long real job can use it too.
  post: <T = any>(url: string, body?: unknown, timeoutMs?: number) =>
    withRetry(() => client.post<T>(url, body, timeoutMs ? { timeout: timeoutMs } : undefined).then((r) => r.data)),
  put: <T = any>(url: string, body?: unknown) =>
    withRetry(() => client.put<T>(url, body).then((r) => r.data)),
  getBinary: (url: string, params?: Record<string, unknown>) =>
    withRetry(() => client.get(url, { params, responseType: "arraybuffer" })),
  postBinary: (url: string, body?: unknown) =>
    withRetry(() => client.post(url, body, { responseType: "arraybuffer" })),
  putBinary: (url: string, body?: unknown) =>
    withRetry(() => client.put(url, body, { responseType: "arraybuffer" })),
  // Voice Phase 2 (streaming) — same client/baseURL/timeout/shared-secret
  // header as every other pyClient call, just with axios's "stream"
  // responseType so the caller gets the raw Node.js Readable the moment
  // headers arrive, instead of axios buffering the whole body first (the
  // entire point of the new /ai/chat/stream SSE endpoint). No retry
  // wrapper here, unlike the other methods: retrying a partially-piped
  // stream after some bytes have already reached the client would mean
  // either double-sending data or silently truncating — the one existing
  // retry case (ECONNREFUSED) fails before any bytes exist either way, so
  // it degrades to a normal connection-error the caller's own .catch/
  // error listener handles, same as any other network failure would.
  postStream: (url: string, body?: unknown) => client.post(url, body, { responseType: "stream" }),
  delete: <T = any>(url: string) => withRetry(() => client.delete<T>(url).then((r) => r.data)),
};
