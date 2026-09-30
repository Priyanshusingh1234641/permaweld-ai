import { useEffect, useState } from 'react'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'
import { useAuthStore } from '../store/authStore'

interface Email {
  id: string
  thread_id: string
  from: string
  subject: string
  date: string
  snippet: string
  is_unread: boolean
}

const ROLES = ['md', 'desk1', 'desk2', 'desk3']

export function Gmail() {
  const user = useAuthStore((s) => s.user)
  const [role, setRole] = useState(user?.role && ROLES.includes(user.role) ? user.role : 'md')
  const [status, setStatus] = useState<{ connected: boolean; web_oauth_configured: boolean } | null>(null)
  const [emails, setEmails] = useState<Email[]>([])
  const [selected, setSelected] = useState<Email | null>(null)
  const [reply, setReply] = useState('')
  const [generatingReply, setGeneratingReply] = useState(false)

  function refreshStatus() {
    apiGet<typeof status>(`/api/gmail/status/${role}`).then(setStatus)
  }
  useEffect(refreshStatus, [role])

  useEffect(() => {
    if (status?.connected) {
      apiGet<{ emails: Email[] }>(`/api/gmail/emails/${role}?max_results=15&unread_only=false`).then((r) => setEmails(r.emails))
    }
  }, [status, role])

  function handleConnect() {
    window.location.href = `/api/gmail/connect/${role}`
  }

  async function handleGenerateReply() {
    if (!selected) return
    setGeneratingReply(true)
    try {
      const res = await apiPost<{ reply: string }>(`/api/gmail/generate-reply/${role}`, { email: selected })
      setReply(res.reply)
    } finally {
      setGeneratingReply(false)
    }
  }

  return (
    <div>
      <TopBar title="Gmail" subtitle="Read, categorize, and reply to business emails" />

      <div className="mb-4 flex items-center gap-3">
        <select className="rounded-lg border border-neutral-200 px-3 py-1.5 text-sm" value={role} onChange={(e) => setRole(e.target.value)}>
          {ROLES.map((r) => (
            <option key={r} value={r}>{r.toUpperCase()}</option>
          ))}
        </select>
        {status && (
          <span className={`rounded-full px-3 py-1 text-xs font-medium ${status.connected ? 'bg-green-100 text-green-800' : 'bg-amber-100 text-amber-800'}`}>
            {status.connected ? 'Connected' : 'Not Connected'}
          </span>
        )}
      </div>

      {!status?.connected && (
        <div className="max-w-xl rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {status?.web_oauth_configured ? (
            <>
              <p className="mb-2">Gmail isn't connected for this role yet.</p>
              <button onClick={handleConnect} className="rounded-lg bg-brand-primary px-4 py-2 text-xs font-medium text-white">
                Connect Gmail
              </button>
            </>
          ) : (
            <p>
              Gmail OAuth isn't configured yet — this needs a one-time setup in Google Cloud Console (create a "Web
              application" OAuth client with redirect URI <code>http://127.0.0.1:8000/gmail/oauth/callback</code>,
              save as <code>web_credentials.json</code>). Ask your developer to complete this step.
            </p>
          )}
        </div>
      )}

      {status?.connected && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="max-h-[600px] space-y-2 overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-3">
            {emails.map((e) => (
              <button
                key={e.id}
                onClick={() => {
                  setSelected(e)
                  setReply('')
                }}
                className={`w-full rounded-lg border p-3 text-left text-sm ${selected?.id === e.id ? 'border-brand-primary bg-brand-tint' : 'border-neutral-100 hover:bg-neutral-50'}`}
              >
                <div className="flex justify-between">
                  <b className={e.is_unread ? 'text-neutral-900' : 'text-neutral-500'}>{e.from}</b>
                  <span className="text-xs text-neutral-400">{e.date}</span>
                </div>
                <p className="truncate text-neutral-700">{e.subject}</p>
                <p className="truncate text-xs text-neutral-400">{e.snippet}</p>
              </button>
            ))}
            {emails.length === 0 && <p className="text-sm text-neutral-400">No emails found.</p>}
          </div>

          <div className="rounded-2xl border border-neutral-200 bg-white p-4">
            {selected ? (
              <>
                <h3 className="font-display text-sm font-semibold text-neutral-800">{selected.subject}</h3>
                <p className="mb-2 text-xs text-neutral-500">From: {selected.from}</p>
                <p className="mb-3 whitespace-pre-wrap text-sm text-neutral-700">{selected.snippet}</p>
                <button onClick={handleGenerateReply} disabled={generatingReply} className="rounded-lg border border-brand-primary/30 px-3 py-1.5 text-xs text-green-800 hover:bg-brand-tint disabled:opacity-50">
                  {generatingReply ? 'Drafting…' : 'AI Draft Reply'}
                </button>
                {reply && (
                  <div className="mt-3">
                    <textarea className="w-full rounded-lg border border-neutral-200 p-2 text-sm" rows={6} value={reply} onChange={(e) => setReply(e.target.value)} />
                    <p className="mt-2 text-xs text-neutral-400">Sending isn't wired up in this build — copy this draft into Gmail directly for now.</p>
                  </div>
                )}
              </>
            ) : (
              <p className="text-sm text-neutral-400">Select an email to view and draft a reply.</p>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
