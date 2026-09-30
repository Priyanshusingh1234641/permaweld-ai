import { useEffect, useState } from 'react'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet, apiPost } from '../lib/apiClient'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'

export function TallyConnect() {
  const [status, setStatus] = useState<{ connected: boolean; config: { host: string; port: number }; company_name: string | null } | null>(null)
  const [host, setHost] = useState('localhost')
  const [port, setPort] = useState(9000)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  function refresh() {
    apiGet<typeof status>('/api/tally-connect/status').then((s) => {
      setStatus(s)
      if (s) {
        setHost(s.config.host)
        setPort(s.config.port)
      }
    })
  }
  useEffect(refresh, [])

  async function handleSaveConfig() {
    setBusy(true)
    try {
      await apiPost('/api/tally-connect/config', { host, port })
      refresh()
      setMessage('Config saved')
    } finally {
      setBusy(false)
    }
  }

  async function handleFetch(type: string) {
    setBusy(true)
    setMessage('')
    try {
      const res = await apiFetch(`/api/tally-connect/fetch/${type}`)
      const data = await res.json()
      setMessage(`${type}: ${data.rows?.length ?? 0} rows fetched from Tally`)
    } catch {
      setMessage('Fetch failed — is Tally running with the HTTP server enabled?')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <TopBar title="Tally Connect" subtitle="Live connection to TallyPrime's built-in HTTP server" />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <MetricCard label="Connection" value={status?.connected ? 'Connected' : 'Not Connected'} variant={status?.connected ? 'green' : 'red'} />
        <MetricCard label="Company" value={status?.company_name ?? '—'} variant="blue" />
      </div>

      {!status?.connected && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Tally not connected. Open TallyPrime → Gateway of Tally → F1 (Help) → Settings → Connectivity → enable the
          HTTP server (default port 9000), then click Save &amp; Test below.
        </div>
      )}

      <div className="mt-6 grid max-w-md grid-cols-2 gap-4">
        <div>
          <label className="mb-1 block text-xs font-medium text-neutral-600">Host</label>
          <input className={inputClass} value={host} onChange={(e) => setHost(e.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-neutral-600">Port</label>
          <input type="number" className={inputClass} value={port} onChange={(e) => setPort(Number(e.target.value))} />
        </div>
      </div>
      <button onClick={handleSaveConfig} disabled={busy} className="mt-3 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
        Save &amp; Test Connection
      </button>

      {status?.connected && (
        <div className="mt-6 flex flex-wrap gap-2">
          <button onClick={() => handleFetch('sales')} disabled={busy} className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50">
            Fetch Sales
          </button>
          <button onClick={() => handleFetch('stock')} disabled={busy} className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50">
            Fetch Stock
          </button>
          <button onClick={() => handleFetch('outstanding')} disabled={busy} className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50">
            Fetch Outstanding
          </button>
        </div>
      )}
      {message && <p className="mt-3 text-sm text-neutral-600">{message}</p>}
    </div>
  )
}
