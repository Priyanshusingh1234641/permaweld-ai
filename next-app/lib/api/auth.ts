import { apiPost } from "./client";
import type { AuthSession, LoginResponse } from "@/types/auth";

export function login(username: string, password: string) {
  return apiPost<LoginResponse>("/api/auth/login", { username, password });
}

export function resetPassword(resetToken: string, newPassword: string) {
  return apiPost<AuthSession>("/api/auth/reset-password", { resetToken, newPassword });
}

export async function refresh(): Promise<AuthSession | null> {
  const res = await fetch("/api/auth/refresh", { method: "POST", credentials: "include" });
  if (!res.ok) return null;
  return res.json() as Promise<AuthSession>;
}

export function logout() {
  return apiPost("/api/auth/logout");
}
