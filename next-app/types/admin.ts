// Multi-person accounts — a shared login (e.g. "md") covers several real
// people, each with their own email (the ONLY address a login code is
// ever sent to for THAT person). Replaces the single account-level email
// a prior pass added.
export interface PersonRow {
  id: string;
  name: string;
  email: string;
}

// Mirrors web/src/pages/Admin.tsx's local shapes exactly.
export interface AdminUserRow {
  role: string;
  name: string;
  desk: string;
  // server/src/routes/admin.routes.ts's GET /users always sends this
  // (empty array when no people are set up yet), never undefined.
  people: PersonRow[];
  // RBAC audit fix (2026-11-19, Fix 2) — server/src/routes/admin.routes.ts's
  // GET /users always sends this (true for every pre-existing user record
  // with no `active` field at all), never undefined.
  active: boolean;
}

export const ROLE_LABELS: Record<string, string> = {
  md: "MD — All access",
  desk1: "Desk1 — Sales",
  desk2: "Desk2 — Tender",
  desk3: "Desk3 — Accounts",
  desk4: "Desk4 — Stock",
};

export interface NewUserFormState {
  username: string;
  password: string;
  name: string;
  role: string;
  desk: string;
}

export interface EditUserFormState {
  newUsername: string;
  name: string;
  role: string;
  desk: string;
}

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON, not
// per account. server/src/auth/trustedDevices.ts's listDevices() never
// includes the device's token hash.
export interface TrustedDeviceRow {
  id: string;
  label: string;
  createdAt: string;
  lastUsedAt: string;
  expiresAt: string;
}

// Admin-issued one-time login bypass (server/src/auth/loginBypass.ts) —
// the plaintext code is returned exactly once, here, for the md user to
// share by phone; never retrievable again after this dialog closes.
export interface LoginBypassResult {
  code: string;
  expiresAt: number;
}

export interface LoginHistoryRow {
  date: string;
  time: string;
  username: string;
  name: string;
  role: string;
  status: string;
}

export interface BackupStats {
  total_backups: number;
  latest_backup: string;
  total_size_mb: number;
  manual_count: number;
  auto_count: number;
}

export interface BackupEntry {
  name: string;
  size_kb: number;
  date: string;
  time: string;
  type: string;
}
