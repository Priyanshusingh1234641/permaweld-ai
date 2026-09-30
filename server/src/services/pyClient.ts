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
  post: <T = any>(url: string, body?: unknown) =>
    withRetry(() => client.post<T>(url, body).then((r) => r.data)),
  getBinary: (url: string, params?: Record<string, unknown>) =>
    withRetry(() => client.get(url, { params, responseType: "arraybuffer" })),
  postBinary: (url: string, body?: unknown) =>
    withRetry(() => client.post(url, body, { responseType: "arraybuffer" })),
  delete: <T = any>(url: string) => withRetry(() => client.delete<T>(url).then((r) => r.data)),
};
