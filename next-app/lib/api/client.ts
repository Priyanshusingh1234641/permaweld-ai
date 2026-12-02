// Same-shape port of web/src/lib/apiClient.ts — reuses the identical
// Express auth endpoints (see PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §2).
// The access token lives only in the Zustand auth store (memory, never
// localStorage); the refresh token is an httpOnly cookie the browser
// attaches automatically via credentials: "include".
import { useAuthStore } from "@/stores/auth-store";
import type { AuthSession } from "@/types/auth";

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, body: unknown, message?: string) {
    super(message ?? `Request failed with status ${status}`);
    this.status = status;
    this.body = body;
  }
}

// CSRF (server/src/middleware/csrf.ts) — double-submit cookie. The
// server sets a non-httpOnly csrf_token cookie alongside the httpOnly
// refresh_token cookie at login/refresh; only the two cookie-only-
// authenticated routes (/auth/refresh, /auth/logout) require it echoed
// back as a header. Every other mutating route is Bearer-token
// authenticated instead, which a cross-site page can't forge anyway.
const CSRF_HEADER = "X-CSRF-Token";

export function getCsrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|; )csrf_token=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : null;
}

function withCsrfHeader(init: RequestInit = {}): RequestInit {
  const csrf = getCsrfToken();
  if (!csrf) return init;
  const headers = new Headers(init.headers);
  headers.set(CSRF_HEADER, csrf);
  return { ...init, headers };
}

// For callers outside apiFetch (lib/api/auth.ts's standalone refresh())
// that build their own fetch() call against a cookie-only-authenticated
// route.
export function getCsrfHeaders(): HeadersInit {
  const csrf = getCsrfToken();
  return csrf ? { [CSRF_HEADER]: csrf } : {};
}

async function refreshAccessToken(): Promise<string | null> {
  const res = await fetch("/api/auth/refresh", withCsrfHeader({ method: "POST", credentials: "include" }));
  if (!res.ok) return null;
  const data = (await res.json()) as AuthSession;
  useAuthStore.getState().setSession(data.accessToken, data.user);
  return data.accessToken;
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const token = useAuthStore.getState().accessToken;
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  // Batch 6 fix: FormData bodies (Doc Reader's file upload) must NOT get a
  // manual Content-Type — fetch sets its own multipart boundary only when
  // the header is absent. Forcing "application/json" here (the previous
  // unconditional behavior) would have broken any multipart upload; no
  // prior feature needed FormData, so this was never exercised until now.
  if (init.body && !headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  // /auth/logout is the one mutating route authenticated solely by the
  // refresh cookie (no Authorization header makes sense once the user is
  // logging out) — it needs the CSRF header too, same as refresh above.
  if (path === "/api/auth/logout") {
    const csrf = getCsrfToken();
    if (csrf) headers.set(CSRF_HEADER, csrf);
  }

  let res = await fetch(path, { ...init, headers, credentials: "include" });

  if (res.status === 401 && path !== "/api/auth/refresh") {
    const newToken = await refreshAccessToken();
    if (newToken) {
      headers.set("Authorization", `Bearer ${newToken}`);
      res = await fetch(path, { ...init, headers, credentials: "include" });
    } else {
      useAuthStore.getState().clearSession();
    }
  }

  return res;
}

async function parseErrorBody(res: Response): Promise<unknown> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

// RBAC audit fix (2026-11-19, Fix 5) — no caller here ever set a
// client-side timeout before this; a genuinely slow-but-working request
// (Forecasting's AI summary, ~30-35s observed live) and a truly hung one
// looked identical to the UI — both just sat there, waiting, forever.
// `timeoutMs` is opt-in (every existing caller that omits it keeps the
// exact same no-timeout behavior) and uses the browser's native
// AbortSignal.timeout(), which turns into a real AbortError the caller's
// own try/catch already handles like any other fetch failure.
export async function apiGet<T>(path: string, options: { timeoutMs?: number } = {}): Promise<T> {
  const res = await apiFetch(path, options.timeoutMs ? { signal: AbortSignal.timeout(options.timeoutMs) } : undefined);
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  return res.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await apiFetch(path, { method: "POST", body: body !== undefined ? JSON.stringify(body) : undefined });
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  return res.json() as Promise<T>;
}

// For multipart file uploads (Doc Reader's /extract) — see the FormData
// carve-out in apiFetch above.
export async function apiPostForm<T>(path: string, form: FormData): Promise<T> {
  const res = await apiFetch(path, { method: "POST", body: form });
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  return res.json() as Promise<T>;
}

export async function apiDelete<T>(path: string): Promise<T> {
  const res = await apiFetch(path, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  return res.json() as Promise<T>;
}

export async function apiPut<T>(path: string, body?: unknown): Promise<T> {
  const res = await apiFetch(path, { method: "PUT", body: body !== undefined ? JSON.stringify(body) : undefined });
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  return res.json() as Promise<T>;
}

function filenameFromContentDisposition(header: string | null): string | null {
  if (!header) return null;
  const match = /filename="?([^";]+)"?/i.exec(header);
  return match ? match[1] : null;
}

// For binary responses (PDF generation/download) — mirrors
// web/src/pages/Quotation.tsx's own res.blob()/Content-Disposition handling,
// never re-implemented as a separate PDF pipeline. quoteNo surfaces the
// X-Quote-No response header — needed by Generate PDF on a brand-new
// quotation, which only learns the real allocated number from this
// response (the pre-save "next number" is just a non-committing peek).
// numberWarning is the backend's non-blocking "this quotation number
// doesn't match your usual pattern" hint (X-Number-Warning) — the
// quotation IS saved, so the caller shows it as a note, never an error.
export interface BlobResponse {
  blob: Blob;
  filename: string | null;
  quoteNo: string | null;
  numberWarning: string | null;
}

function blobMeta(res: Response): Omit<BlobResponse, "blob"> {
  return {
    filename: filenameFromContentDisposition(res.headers.get("Content-Disposition")),
    quoteNo: res.headers.get("X-Quote-No"),
    numberWarning: res.headers.get("X-Number-Warning"),
  };
}

export async function apiPostBlob(path: string, body: unknown): Promise<BlobResponse> {
  const res = await apiFetch(path, { method: "POST", body: JSON.stringify(body) });
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  const blob = await res.blob();
  return { blob, ...blobMeta(res) };
}

export async function apiPutBlob(path: string, body: unknown): Promise<BlobResponse> {
  const res = await apiFetch(path, { method: "PUT", body: JSON.stringify(body) });
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  const blob = await res.blob();
  return { blob, ...blobMeta(res) };
}

export async function apiGetBlob(path: string): Promise<{ blob: Blob; filename: string | null }> {
  const res = await apiFetch(path);
  if (!res.ok) throw new ApiError(res.status, await parseErrorBody(res));
  const blob = await res.blob();
  return { blob, filename: filenameFromContentDisposition(res.headers.get("Content-Disposition")) };
}
