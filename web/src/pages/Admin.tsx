import { useEffect, useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet, apiPost } from '../lib/apiClient'
import { cn } from '../lib/utils'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'

interface UserRow {
  role: string
  name: string
  desk: string
}

const ROLE_LABELS: Record<string, string> = {
  md: 'MD — All access',
  desk1: 'Desk1 — Sales',
  desk2: 'Desk2 — Tender',
  desk3: 'Desk3 — Accounts',
  desk4: 'Desk4 — Stock',
}

function EditUserRow({ username, user, onDone }: { username: string; user: UserRow; onDone: () => void }) {
  const [form, setForm] = useState({ newUsername: username, name: user.name, role: user.role, desk: user.desk })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function handleSave() {
    setSaving(true)
    setError('')
    try {
      await apiFetch(`/api/admin/users/${username}`, { method: 'PUT', body: JSON.stringify(form) })
      onDone()
    } catch {
      setError('Save failed — check the username is not already taken')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="rounded-lg border border-brand-primary/30 bg-brand-tint/40 p-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <input
          className={inputClass}
          placeholder="Username"
          value={form.newUsername}
          onChange={(e) => setForm({ ...form, newUsername: e.target.value })}
        />
        <input className={inputClass} placeholder="Full Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <select className={inputClass} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
          {Object.entries(ROLE_LABELS).map(([r, label]) => (
            <option key={r} value={r}>
              {label}
            </option>
          ))}
        </select>
        <input className={inputClass} placeholder="Desk" value={form.desk} onChange={(e) => setForm({ ...form, desk: e.target.value })} />
      </div>
      <div className="mt-2 flex gap-2">
        <button onClick={handleSave} disabled={saving} className="rounded-lg bg-brand-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
          {saving ? 'Saving…' : 'Save Changes'}
        </button>
        <button onClick={onDone} className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50">
          Cancel
        </button>
      </div>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </div>
  )
}

function UsersTab() {
  const [users, setUsers] = useState<Record<string, UserRow>>({})
  const [newUser, setNewUser] = useState({ username: '', password: '', name: '', role: 'desk1', desk: '' })
  const [resetTarget, setResetTarget] = useState<string | null>(null)
  const [editTarget, setEditTarget] = useState<string | null>(null)
  const [newPassword, setNewPassword] = useState('')
  const [status, setStatus] = useState('')

  function refresh() {
    apiGet<{ users: Record<string, UserRow> }>('/api/admin/users').then((r) => setUsers(r.users))
  }
  useEffect(refresh, [])

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault()
    try {
      await apiPost('/api/admin/users', newUser)
      setStatus(`User ${newUser.username} added`)
      setNewUser({ username: '', password: '', name: '', role: 'desk1', desk: '' })
      refresh()
    } catch {
      setStatus('Failed to add user')
    }
  }

  async function handleDelete(username: string) {
    if (!confirm(`Delete user ${username}?`)) return
    await apiFetch(`/api/admin/users/${username}`, { method: 'DELETE' })
    refresh()
  }

  async function handleResetPassword(username: string) {
    await apiPost(`/api/admin/users/${username}/reset-password`, { newPassword })
    setStatus(`Password reset for ${username}`)
    setResetTarget(null)
    setNewPassword('')
  }

  return (
    <div>
      <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">All Users</h3>
      <div className="mb-6 space-y-2">
        {Object.entries(users).map(([username, u]) =>
          editTarget === username ? (
            <EditUserRow
              key={username}
              username={username}
              user={u}
              onDone={() => {
                setEditTarget(null)
                refresh()
              }}
            />
          ) : (
            <div key={username} className="flex items-center justify-between rounded-lg border border-neutral-200 p-3 text-sm">
              <div>
                <b>{username}</b> — {u.name} ({ROLE_LABELS[u.role] ?? u.role}, {u.desk})
              </div>
              <div className="flex gap-2">
                {resetTarget === username ? (
                  <>
                    <input
                      type="password"
                      placeholder="New password"
                      className="rounded-lg border border-neutral-200 px-2 py-1 text-xs"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                    />
                    <button onClick={() => handleResetPassword(username)} className="rounded-lg border border-brand-primary/30 px-2 py-1 text-xs text-green-800">
                      Save
                    </button>
                  </>
                ) : (
                  <button onClick={() => setResetTarget(username)} className="rounded-lg border border-neutral-200 px-2 py-1 text-xs hover:bg-neutral-50">
                    Reset Password
                  </button>
                )}
                <button onClick={() => setEditTarget(username)} className="rounded-lg border border-neutral-200 px-2 py-1 text-xs hover:bg-neutral-50">
                  Edit
                </button>
                <button onClick={() => handleDelete(username)} className="rounded-lg border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50">
                  Delete
                </button>
              </div>
            </div>
          )
        )}
      </div>

      <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">Add User</h3>
      <form onSubmit={handleAdd} className="grid max-w-xl grid-cols-2 gap-3">
        <input className={inputClass} placeholder="Username" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} />
        <input type="password" className={inputClass} placeholder="Password" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} />
        <input className={inputClass} placeholder="Full Name" value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} />
        <input className={inputClass} placeholder="Desk" value={newUser.desk} onChange={(e) => setNewUser({ ...newUser, desk: e.target.value })} />
        <select className={inputClass} value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
          {Object.entries(ROLE_LABELS).map(([r, label]) => (
            <option key={r} value={r}>
              {label}
            </option>
          ))}
        </select>
        <button type="submit" className="rounded-lg bg-brand-primary py-2 text-sm font-medium text-white">
          Add User
        </button>
      </form>
      {status && <p className="mt-2 text-sm text-green-700">{status}</p>}
    </div>
  )
}

interface HistoryRow {
  date: string
  time: string
  username: string
  name: string
  role: string
  status: string
}

function downloadCsv(rows: HistoryRow[]) {
  const cols: (keyof HistoryRow)[] = ['date', 'time', 'username', 'name', 'role', 'status']
  const csv = [cols.join(','), ...rows.map((r) => cols.map((c) => `"${String(r[c] ?? '').replace(/"/g, '""')}"`).join(','))].join('\n')
  const blob = new Blob([csv], { type: 'text/csv' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'login_history.csv'
  a.click()
  URL.revokeObjectURL(url)
}

function LoginHistoryTab() {
  const [history, setHistory] = useState<HistoryRow[]>([])
  const [userFilter, setUserFilter] = useState('All')
  const [statusFilter, setStatusFilter] = useState('All')
  const [showN, setShowN] = useState('50')

  function refresh() {
    apiGet<{ history: HistoryRow[] }>('/api/admin/login-history').then((r) => setHistory(r.history))
  }
  useEffect(refresh, [])

  async function handleClear() {
    if (!confirm('Clear all login history? This cannot be undone.')) return
    await apiFetch('/api/admin/login-history', { method: 'DELETE' })
    refresh()
  }

  const usersList = ['All', ...Array.from(new Set(history.map((h) => h.username))).sort()]
  let filtered = history
  if (userFilter !== 'All') filtered = filtered.filter((h) => h.username === userFilter)
  if (statusFilter !== 'All') filtered = filtered.filter((h) => h.status === statusFilter)
  const shown = showN === 'All' ? filtered : filtered.slice(0, Number(showN))

  const totalLogins = history.filter((h) => h.status === 'success').length
  const failedLogins = history.filter((h) => h.status === 'failed').length
  const uniqueUsers = new Set(history.map((h) => h.username)).size
  const failedRecent = history.slice(0, 20).filter((h) => h.status === 'failed').length

  return (
    <div>
      {failedRecent >= 3 && (
        <div className="mb-4 rounded-lg border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-800">
          Warning: {failedRecent} failed login attempts in the last 20 records!
        </div>
      )}

      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-sm shadow-sm">
          Total Logins: <b className="tabular-nums text-neutral-900">{totalLogins}</b>
        </div>
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-sm shadow-sm">
          Failed Attempts: <b className={cn('tabular-nums', failedLogins > 0 ? 'text-red-600' : 'text-neutral-900')}>{failedLogins}</b>
        </div>
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-sm shadow-sm">
          Unique Users: <b className="tabular-nums text-neutral-900">{uniqueUsers}</b>
        </div>
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-sm shadow-sm">
          Total Records: <b className="tabular-nums text-neutral-900">{history.length}</b>
        </div>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <select className={`${inputClass} w-auto`} value={userFilter} onChange={(e) => setUserFilter(e.target.value)}>
          {usersList.map((u) => (
            <option key={u}>{u}</option>
          ))}
        </select>
        <select className={`${inputClass} w-auto`} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option>All</option>
          <option value="success">success</option>
          <option value="failed">failed</option>
        </select>
        <select className={`${inputClass} w-auto`} value={showN} onChange={(e) => setShowN(e.target.value)}>
          {['25', '50', '100', '200', 'All'].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
        <button onClick={() => downloadCsv(shown)} className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50">
          Download CSV
        </button>
        <button onClick={handleClear} className="rounded-lg border border-red-200 px-3 py-1.5 text-xs text-red-600 hover:bg-red-50">
          Clear All History
        </button>
      </div>

      <p className="mb-2 text-xs text-neutral-400">Showing {shown.length} of {filtered.length} filtered records</p>

      <div className="overflow-x-auto rounded-xl border border-neutral-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-brand-tint">
            <tr>
              <th className="px-3 py-2">Date</th>
              <th className="px-3 py-2">Time</th>
              <th className="px-3 py-2">Username</th>
              <th className="px-3 py-2">Name</th>
              <th className="px-3 py-2">Role</th>
              <th className="px-3 py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((h, i) => (
              <tr key={i} className="border-t border-neutral-100">
                <td className="px-3 py-1.5">{String(h.date)}</td>
                <td className="px-3 py-1.5">{String(h.time)}</td>
                <td className="px-3 py-1.5">{String(h.username)}</td>
                <td className="px-3 py-1.5">{String(h.name)}</td>
                <td className="px-3 py-1.5">{String(h.role)}</td>
                <td className={`px-3 py-1.5 ${h.status === 'success' ? 'text-green-700' : 'text-red-600'}`}>{String(h.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function BackupTab() {
  const [stats, setStats] = useState<any>(null)
  const [backups, setBackups] = useState<any[]>([])
  const [running, setRunning] = useState(false)

  function refresh() {
    apiGet('/api/backup/stats').then(setStats)
    apiGet<{ backups: any[] }>('/api/backup/list').then((r) => setBackups(r.backups))
  }
  useEffect(refresh, [])

  async function handleRun() {
    setRunning(true)
    try {
      await apiFetch('/api/backup/run?backup_type=manual', { method: 'POST' })
      refresh()
    } finally {
      setRunning(false)
    }
  }

  return (
    <div>
      {stats && (
        <div className="mb-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div className="rounded-lg border border-neutral-200 p-3">
            Total: <b>{stats.total_backups}</b>
          </div>
          <div className="rounded-lg border border-neutral-200 p-3">
            Latest: <b>{stats.latest_backup}</b>
          </div>
          <div className="rounded-lg border border-neutral-200 p-3">
            Size: <b>{stats.total_size_mb} MB</b>
          </div>
          <div className="rounded-lg border border-neutral-200 p-3">
            Manual/Auto: <b>{stats.manual_count}/{stats.auto_count}</b>
          </div>
        </div>
      )}
      <button onClick={handleRun} disabled={running} className="mb-4 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
        {running ? 'Running…' : 'Run Backup Now'}
      </button>
      <div className="space-y-2">
        {backups.map((b) => (
          <div key={b.name} className="rounded-lg border border-neutral-200 p-3 text-sm">
            {b.name} — {b.size_kb} KB — {b.date} {b.time} ({b.type})
          </div>
        ))}
      </div>
    </div>
  )
}

export function Admin() {
  return (
    <div>
      <TopBar title="Admin" subtitle="Users, login history, and backups" />
      <Tabs defaultValue="users">
        <TabsList>
          <TabsTrigger value="users">Users</TabsTrigger>
          <TabsTrigger value="history">Login History</TabsTrigger>
          <TabsTrigger value="backup">Backup</TabsTrigger>
        </TabsList>
        <TabsContent value="users">
          <UsersTab />
        </TabsContent>
        <TabsContent value="history">
          <LoginHistoryTab />
        </TabsContent>
        <TabsContent value="backup">
          <BackupTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
