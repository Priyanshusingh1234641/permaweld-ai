import { apiDelete, apiGet, apiPost, apiPut } from "./client";
import type { AdminUserRow, BackupEntry, BackupStats, EditUserFormState, LoginBypassResult, LoginHistoryRow, NewUserFormState, PersonRow, TrustedDeviceRow } from "@/types/admin";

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

// Multi-person accounts — each account's own list of real people, each
// with an optional email (the ONLY address a login code is ever sent to
// for THAT person). md-only; server/src/routes/admin.routes.ts audits
// every write.
export function addPerson(username: string, data: { name: string; email?: string }) {
  return apiPost<{ person: PersonRow }>(`/api/admin/users/${encodeURIComponent(username)}/people`, data);
}

export function updatePerson(username: string, personId: string, patch: { name?: string; email?: string }) {
  return apiPut<{ person: PersonRow }>(`/api/admin/users/${encodeURIComponent(username)}/people/${encodeURIComponent(personId)}`, patch);
}

export function removePerson(username: string, personId: string) {
  return apiDelete<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/people/${encodeURIComponent(personId)}`);
}

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON,
// md-visible, revocable. server/src/routes/admin.routes.ts's own guard
// rails (person must exist, device must exist) are the real enforcement.
export function getDevices(username: string, personId: string) {
  return apiGet<{ devices: TrustedDeviceRow[] }>(`/api/admin/users/${encodeURIComponent(username)}/people/${encodeURIComponent(personId)}/devices`);
}

export function revokeDevice(username: string, personId: string, deviceId: string) {
  return apiDelete<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/people/${encodeURIComponent(personId)}/devices/${encodeURIComponent(deviceId)}`);
}

export function revokeAllDevices(username: string, personId: string) {
  return apiPost<{ status: string }>(`/api/admin/users/${encodeURIComponent(username)}/people/${encodeURIComponent(personId)}/devices/revoke-all`);
}

// Admin-issued one-time login bypass — md-only; server/src/routes/
// admin.routes.ts rate-limits this and audits who/for whom/when, never
// the code. The plaintext code comes back exactly once in this response.
export function issueLoginBypass(username: string, personId: string) {
  return apiPost<LoginBypassResult>(`/api/admin/users/${encodeURIComponent(username)}/people/${encodeURIComponent(personId)}/login-bypass`);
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
