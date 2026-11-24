// Mirrors web/src/pages/Admin.tsx's local shapes exactly.
export interface AdminUserRow {
  role: string;
  name: string;
  desk: string;
  // Email-code login verification — server/src/routes/admin.routes.ts's
  // GET /users always sends this (empty string for a user with no email
  // set yet), never undefined.
  email: string;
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
  email: string;
}

export interface EditUserFormState {
  newUsername: string;
  name: string;
  role: string;
  desk: string;
  email: string;
}

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) —
// server/src/auth/trustedDevices.ts's listDevices() never includes the
// device's token hash.
export interface TrustedDeviceRow {
  id: string;
  label: string;
  createdAt: string;
  lastUsedAt: string;
  expiresAt: string;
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
