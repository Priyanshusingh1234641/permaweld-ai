import { apiDelete, apiGet, apiPost, apiPut } from "./client";
import type { AdminUserRow, BackupEntry, BackupStats, EditUserFormState, LoginHistoryRow, NewUserFormState, TrustedDeviceRow } from "@/types/admin";

// Reuses the identical Express routes web/src/pages/Admin.tsx calls
// (server/src/routes/admin.routes.ts, server/src/routes/backup.routes.ts) —
// md-only. Every write here is a REAL action against the live users.json/
// login history/backups — never called during this migration's own
// testing (creating/deleting a real account, resetting a real password,
// clearing real history, or running a real backup are all live,
// side-effecting actions outside what verification should trigger).
export function getUsers() {
  return apiGet<{ users: Record<string, AdminUserRow> }>("/api/admin/users");
}

export function addUser(data: NewUserFormState) {
  return apiPost<{ status: string }>("/api/admin/users", data);
}

export function editUser(username: string, patch: EditUserFormState) {
  return apiPut<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}`, patch);
}

export function deleteUser(username: string) {
  return apiDelete<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}`);
}

export function resetUserPassword(username: string, newPassword: string) {
  return apiPost<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/reset-password`, { newPassword });
}

// RBAC audit fix (2026-11-19, Fix 2) — reversible alternative to delete;
// server/src/routes/admin.routes.ts's own guard rails (never yourself,
// never the last active md) are the real enforcement, mirrored
// client-side in users-tab.tsx for the same immediate-feedback reason
// deleteDisabledReason() already mirrors delete's rules.
export function setUserActive(username: string, active: boolean) {
  return apiPost<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/active`, { active });
}

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — md-visible,
// revocable. server/src/routes/admin.routes.ts's own guard rails (user
// must exist, device must exist) are the real enforcement.
export function getDevices(username: string) {
  return apiGet<{ devices: TrustedDeviceRow[] }>(`/api/admin/users/${encodeURIComponent(username)}/devices`);
}

export function revokeDevice(username: string, deviceId: string) {
  return apiDelete<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/devices/${encodeURIComponent(deviceId)}`);
}

export function revokeAllDevices(username: string) {
  return apiPost<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/devices/revoke-all`);
}

export function getLoginHistory() {
  return apiGet<{ history: LoginHistoryRow[] }>("/api/admin/login-history");
}

export function clearLoginHistory() {
  return apiDelete<{ status: string }>("/api/admin/login-history");
}

export function getBackupStats() {
  return apiGet<BackupStats>("/api/backup/stats");
}

export function getBackupList() {
  return apiGet<{ backups: BackupEntry[] }>("/api/backup/list");
}

export function runBackupNow() {
  return apiPost<{ status: string }>("/api/backup/run?backup_type=manual");
}
