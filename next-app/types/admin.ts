// Mirrors web/src/pages/Admin.tsx's local shapes exactly.
export interface AdminUserRow {
  role: string;
  name: string;
  desk: string;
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
