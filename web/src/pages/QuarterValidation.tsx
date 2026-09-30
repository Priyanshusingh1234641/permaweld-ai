import { useEffect, useState } from 'react'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function QuarterValidation() {
  const [data, setData] = useState<any>(null)
  const [aiValidation, setAiValidation] = useState<string | null>(null)
  const [loadingAi, setLoadingAi] = useState(false)

  useEffect(() => {
    apiGet('/api/quarter-validation/report').then(setData)
  }, [])

  async function handleValidate() {
    setLoadingAi(true)
    try {
      const res = await apiGet<{ validation: string }>('/api/quarter-validation/ai-validation')
      setAiValidation(res.validation)
    } finally {
      setLoadingAi(false)
    }
  }

  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <TopBar title="Quarter Validation" subtitle={`${data.quarter} — ${data.period}`} />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <MetricCard label="Current Quarter Revenue" value={formatRupees(data.current_revenue)} variant="green" />
        <MetricCard label="Current Quarter Orders" value={`${data.current_orders}`} variant="blue" />
      </div>

      {data.quarterly_data.length > 0 && (
        <div className="mt-6">
          <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">Quarterly Sales Trend</h3>
          <div className="overflow-x-auto rounded-xl border border-neutral-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-brand-tint">
                <tr>
                  <th className="px-3 py-2">Quarter</th>
                  <th className="px-3 py-2">Year</th>
                  <th className="px-3 py-2">Revenue</th>
                  <th className="px-3 py-2">Transactions</th>
                  <th className="px-3 py-2">Customers</th>
                </tr>
              </thead>
              <tbody>
                {data.quarterly_data.map((r: any, i: number) => (
                  <tr key={i} className="border-t border-neutral-100">
                    <td className="px-3 py-1.5">{r.quarter}</td>
                    <td className="px-3 py-1.5">{r.year}</td>
                    <td className="px-3 py-1.5">{formatRupees(r.revenue)}</td>
                    <td className="px-3 py-1.5">{r.transactions}</td>
                    <td className="px-3 py-1.5">{r.customers}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {data.top_customers.length === 0 && data.customer_movement.length === 0 && (
        <p className="mt-4 text-sm text-neutral-500">No data yet for the current quarter.</p>
      )}

      <button onClick={handleValidate} disabled={loadingAi} className="mt-6 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
        {loadingAi ? 'Analyzing…' : 'Get AI Validation'}
      </button>
      {aiValidation && (
        <div className="mt-4 whitespace-pre-wrap rounded-2xl border border-neutral-200 bg-white p-5 text-sm leading-relaxed text-neutral-800">
          {aiValidation}
        </div>
      )}
    </div>
  )
}
