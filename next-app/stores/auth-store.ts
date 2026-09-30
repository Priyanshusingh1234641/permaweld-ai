// Same shape as web/src/store/authStore.ts. Server data (user session) is
// technically "server state," but it is intentionally kept here rather
// than in TanStack Query: it must be readable synchronously by
// lib/api/client.ts on every request (a query hook cannot be read outside
// a component), and it already has its own bespoke refresh lifecycle. This
// mirrors the Vite app's own established pattern exactly rather than
// inventing a different one for the same problem.
import { create } from "zustand";
import type { AuthUser, Role } from "@/types/auth";

interface AuthState {
  accessToken: string | null;
  user: AuthUser | null;
  setSession: (accessToken: string, user: AuthUser) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  user: null,
  setSession: (accessToken, user) => set({ accessToken, user }),
  clearSession: () => set({ accessToken: null, user: null }),
}));

// Each desk's own primary domain page. desk1→Sales, desk2→Tender,
// desk3→Outstanding (their ACCOUNTS_ROLES home), desk4→Stock Overview
// (their STOCK_ROLES home) — all real, permitted pages (see
// next-app/lib/domain/roles.ts). desk3/desk4 originally landed on Data
// Entry at Batch 2 because neither had a domain page built yet at that
// time; both have had one since (Outstanding, Stock) and this mapping was
// simply never updated — a stale-mapping fix, not a new page or a new
// permission (Phase 15 Role Journey Audit finding).
export const ROLE_HOME: Record<Role, string> = {
  md: "/dashboard",
  desk1: "/sales",
  desk2: "/tender",
  desk3: "/outstanding",
  desk4: "/stock",
};
