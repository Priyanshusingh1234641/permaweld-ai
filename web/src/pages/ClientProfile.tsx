import { useEffect, useState } from 'react'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

interface ClientData {
  client: string
  sales_revenue: number
  sales_transactions: number
  billed: number
  collected: number
  tender_count: number
  tender_value: number
  outstanding: number
}

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function ClientProfile() {
  const [clients, setClients] = useState<string[]>([])
  const [selected, setSelected] = useState('')
  const [data, setData] = useState<ClientData | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    apiGet<{ clients: string[] }>('/api/client/list').then((res) => setClients(res.clients))
  }, [])

  useEffect(() => {
    if (!selected) return
    setLoading(true)
    apiGet<ClientData>(`/api/client/${encodeURIComponent(selected)}`)
      .then(setData)
      .finally(() => setLoading(false))
  }, [selected])

  return (
    <div>
      <TopBar title="Client Profile" subtitle="Complete sales, billing, and tender history for a client" />

      <select
        className="mb-6 w-full max-w-md rounded-lg border border-neutral-200 px-3 py-2 text-sm"
        value={selected}
        onChange={(e) => setSelected(e.target.value)}
      >
        <option value="">Select a client…</option>
        {clients.map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </select>

      {loading && <p className="text-sm text-neutral-500">Loading…</p>}

      {data && !loading && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard label="Sales Revenue" value={formatRupees(data.sales_revenue)} variant="green" />
          <MetricCard label="Billed / Collected" value={`${formatRupees(data.billed)} / ${formatRupees(data.collected)}`} variant="blue" />
          <MetricCard label="Tenders" value={`${data.tender_count} (${formatRupees(data.tender_value)})`} variant="orange" />
          <MetricCard label="Outstanding" value={formatRupees(data.outstanding)} variant={data.outstanding > 0 ? 'red' : 'green'} />
        </div>
      )}
    </div>
  )
}
