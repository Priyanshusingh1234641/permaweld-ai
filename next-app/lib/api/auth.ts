import { apiPost, getCsrfHeaders } from "./client";
import type { AuthSession, ChoosePersonResponse, LoginResponse, VerifyCodeResponse } from "@/types/auth";

export function login(username: string, password: string) {
  return apiPost<LoginResponse>("/api/auth/login", { username, password });
}

// Multi-person accounts — completes a login that returned
// {chooseIdentity, accountToken, people} from /login ("Who are you?").
export function choosePerson(accountToken: string, personId: string) {
  return apiPost<ChoosePersonResponse>("/api/auth/choose-person", { accountToken, personId });
}

export function resetPassword(resetToken: string, newPassword: string) {
  return apiPost<AuthSession>("/api/auth/reset-password", { resetToken, newPassword });
}

// Email-code login verification — completes a login that returned
// {pendingTwoFactor, loginToken} from /login instead of a real session.
export function verifyCode(loginToken: string, code: string) {
  return apiPost<VerifyCodeResponse>("/api/auth/verify-code", { loginToken, code });
}

export function resendCode(loginToken: string) {
  return apiPost<{ status: string }>("/api/auth/resend-code", { loginToken });
}

export async function refresh(): Promise<AuthSession | null> {
  const res = await fetch("/api/auth/refresh", { method: "POST", credentials: "include", headers: getCsrfHeaders() });
  if (!res.ok) return null;
  return res.json() as Promise<AuthSession>;
}

export function logout() {
  return apiPost("/api/auth/logout");
}

// md backup recovery codes — self-service, md-only (server/src/routes/
// auth.routes.ts's requireRole("md")). Replaces any existing unused
// codes outright; the plaintext is returned exactly once, here.
export function generateRecoveryCodes() {
  return apiPost<{ codes: string[] }>("/api/auth/recovery-codes/generate");
}
