import { create } from 'zustand'

export interface AuthUser {
  username: string
  role: string
  name: string
}

interface AuthState {
  accessToken: string | null
  user: AuthUser | null
  setSession: (accessToken: string, user: AuthUser) => void
  clearSession: () => void
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  user: null,
  setSession: (accessToken, user) => set({ accessToken, user }),
  clearSession: () => set({ accessToken: null, user: null }),
}))

export const ROLE_DEFAULT_PAGE: Record<string, string> = {
  md: '/overview',
  desk1: '/sales',
  desk2: '/tender',
  desk3: '/accounts',
  desk4: '/stock',
}
