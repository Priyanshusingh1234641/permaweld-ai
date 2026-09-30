import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiPost } from '../lib/apiClient'
import { ROLE_DEFAULT_PAGE, useAuthStore } from '../store/authStore'

type LoginResponse =
  | { mustReset: true; resetToken: string }
  | { accessToken: string; user: { username: string; role: string; name: string } }

export function Login() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [resetToken, setResetToken] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const setSession = useAuthStore((s) => s.setSession)
  const navigate = useNavigate()

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const data = await apiPost<LoginResponse>('/api/auth/login', { username, password })
      if ('mustReset' in data) {
        setResetToken(data.resetToken)
      } else {
        setSession(data.accessToken, data.user)
        navigate(ROLE_DEFAULT_PAGE[data.user.role] ?? '/overview')
      }
    } catch {
      setError('Invalid username or password')
    } finally {
      setLoading(false)
    }
  }

  async function handleReset(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const data = await apiPost<{ accessToken: string; user: { username: string; role: string; name: string } }>(
        '/api/auth/reset-password',
        { resetToken, newPassword }
      )
      setSession(data.accessToken, data.user)
      navigate(ROLE_DEFAULT_PAGE[data.user.role] ?? '/overview')
    } catch {
      setError('Could not set new password — try logging in again')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="brand-login-gradient relative flex min-h-screen items-center justify-center overflow-hidden">
      <div className="pointer-events-none absolute -left-24 -top-24 h-96 w-96 rounded-full bg-brand-mint/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 -right-24 h-96 w-96 rounded-full bg-brand-primary/20 blur-3xl" />

      <div className="relative w-full max-w-sm animate-page-in rounded-2xl border border-white/10 bg-white/10 p-8 shadow-2xl shadow-black/40 backdrop-blur-lg">
        <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-white/95 p-2 shadow-[0_0_24px_rgba(251,191,36,0.35)]">
          <img src="/permaweld_logo.png" alt="Permaweld" className="h-full w-full object-contain" />
        </div>
        <h1 className="font-display mb-1 text-center text-2xl font-semibold tracking-tight text-brand-mint">Permaweld AI</h1>
        <p className="mb-6 text-center text-sm text-white/60">Business Intelligence Dashboard</p>

        {!resetToken ? (
          <form onSubmit={handleLogin} className="space-y-4">
            <input
              className="w-full rounded-lg border border-white/20 bg-white/10 px-4 py-2.5 text-white placeholder-white/40 outline-none transition-all duration-200 focus:border-brand-mint focus:bg-white/[0.15] focus:shadow-[0_0_0_3px_rgba(251,191,36,0.15)]"
              placeholder="Username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoFocus
            />
            <input
              type="password"
              className="w-full rounded-lg border border-white/20 bg-white/10 px-4 py-2.5 text-white placeholder-white/40 outline-none transition-all duration-200 focus:border-brand-mint focus:bg-white/[0.15] focus:shadow-[0_0_0_3px_rgba(251,191,36,0.15)]"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {error && <p className="text-sm text-red-300">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-gradient-to-r from-brand-primary to-brand-light py-2.5 font-medium text-white shadow-lg shadow-brand-primary/20 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-xl hover:shadow-brand-primary/30 disabled:opacity-50 disabled:hover:translate-y-0"
            >
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleReset} className="space-y-4">
            <p className="text-sm text-white/70">
              First-time security upgrade — set a new password (min 8 characters) to continue.
            </p>
            <input
              type="password"
              className="w-full rounded-lg border border-white/20 bg-white/10 px-4 py-2.5 text-white placeholder-white/40 outline-none transition-all duration-200 focus:border-brand-mint focus:bg-white/[0.15] focus:shadow-[0_0_0_3px_rgba(251,191,36,0.15)]"
              placeholder="New password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              autoFocus
              minLength={8}
            />
            {error && <p className="text-sm text-red-300">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-gradient-to-r from-brand-primary to-brand-light py-2.5 font-medium text-white shadow-lg shadow-brand-primary/20 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-xl hover:shadow-brand-primary/30 disabled:opacity-50 disabled:hover:translate-y-0"
            >
              {loading ? 'Saving…' : 'Set password & continue'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
