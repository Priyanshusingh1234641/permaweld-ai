import { useEffect, useState } from 'react'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet } from '../lib/apiClient'

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function LiveSync() {
  const [status, setStatus] = useState<any>(null)
  const [summary, setSummary] = useState<any>(null)
  const [syncing, setSyncing] = useState(false)
  const [message, setMessage] = useState('')

  function refresh() {
    apiGet('/api/live-sync/status').then(setStatus)
    apiGet('/api/live-sync/today-summary').then(setSummary)
  }
  useEffect(refresh, [])

  async function handleSync() {
    setSyncing(true)
    setMessage('')
    try {
      const res = await apiFetch('/api/live-sync/sync', { method: 'POST' })
      const data = await res.json()
      setMessage(data.status === 'success' ? 'Sync complete!' : `Sync error: ${data.error}`)
      refresh()
    } catch {
      setMessage('Sync failed')
    } finally {
      setSyncing(false)
    }
  }

  return (
    <div>
      <TopBar title="Live Sync" subtitle="Loads Tally Excel exports into the local database and generates alerts" />

      <button onClick={handleSync} disabled={syncing} className="mb-4 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
        {syncing ? 'Syncing…' : 'Run Sync Now'}
      </button>
      {message && <p className="mb-4 text-sm text-neutral-600">{message}</p>}

      {summary && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <MetricCard label="Today's Revenue" value={formatRupees(summary.today_revenue)} variant="green" />
          <MetricCard label="Today's Transactions" value={`${summary.today_txns ?? 0}`} variant="blue" />
          <MetricCard label="Total Outstanding" value={formatRupees(summary.total_outstanding)} variant="orange" />
          <MetricCard label="USD/INR" value={`₹${summary.usd_inr}`} variant="blue" />
        </div>
      )}

      {status?.alerts?.length > 0 && (
        <div className="mt-6">
          <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">
            Live Alerts ({status.critical_count} critical, {status.high_count} high)
          </h3>
          <div className="space-y-2">
            {status.alerts.map((a: any, i: number) => (
              <div key={i} className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
                <span className="mr-2 rounded-full bg-white/60 px-2 py-0.5 text-xs font-semibold">{a.priority}</span>
                {a.message}
              </div>
            ))}
          </div>
        </div>
      )}

      {status?.sync_status?.files && (
        <div className="mt-6 grid grid-cols-1 gap-2 text-sm sm:grid-cols-3">
          {Object.entries(status.sync_status.files).map(([name, info]: [string, any]) => (
            <div key={name} className="rounded-lg border border-neutral-200 p-3">
              {name}: <b className={info.exists ? (info.fresh ? 'text-green-700' : 'text-amber-700') : 'text-red-600'}>
                {info.exists ? `${info.age_hrs}h old` : 'Missing'}
              </b>
            </div>
          ))}
        </div>
      )}
      <p className="mt-4 text-xs text-neutral-400">Last sync: {status?.last_sync === 'Never' ? 'Never' : status?.last_sync}</p>
    </div>
  )
}
