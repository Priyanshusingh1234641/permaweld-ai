import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { ROLE_DEFAULT_PAGE, useAuthStore } from '../store/authStore'

export function RoleRoute({ allow, children }: { allow: string[]; children: ReactNode }) {
  const user = useAuthStore((s) => s.user)
  if (!user) return <Navigate to="/login" replace />
  if (!allow.includes(user.role)) return <Navigate to={ROLE_DEFAULT_PAGE[user.role] ?? '/login'} replace />
  return <>{children}</>
}
