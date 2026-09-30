import { useEffect, useState } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

interface SalesOverview {
  total_revenue: number
  total_clients: number
  total_transactions: number
  monthly: { month: string; revenue: number }[]
  quarterly: { quarter: string; revenue: number }[]
  top_clients: { client: string; revenue: number }[]
  product_mix: { product: string; revenue: number }[]
}

const PIE_COLORS = ['#B45309', '#D97706', '#FBBF24', '#1565C0', '#E65100', '#6A1B9A', '#C62828', '#0D47A1', '#BF360C', '#4A148C']

function formatRupees(value: number): string {
  return `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function Sales() {
  const [years, setYears] = useState<string[]>([])
  const [year, setYear] = useState('')
  const [data, setData] = useState<SalesOverview | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiGet<{ years: string[] }>('/api/sales/years').then((res) => {
      setYears(res.years)
      setYear(res.years[res.years.length - 1] ?? '')
    })
  }, [])

  useEffect(() => {
    if (!year) return
    setLoading(true)
    apiGet<SalesOverview>(`/api/sales/overview?year=${encodeURIComponent(year)}`)
      .then(setData)
      .finally(() => setLoading(false))
  }, [year])

  return (
    <div>
      <div className="flex items-center justify-between">
        <TopBar title="Sales" subtitle="Revenue, clients, and product performance" />
        <select
          className="h-fit rounded-lg border border-neutral-200 px-3 py-1.5 text-sm"
          value={year}
          onChange={(e) => setYear(e.target.value)}
        >
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>

      {loading || !data ? (
        <p className="text-sm text-neutral-500">Loading…</p>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <MetricCard label="Total Revenue" value={formatRupees(data.total_revenue)} variant="green" />
            <MetricCard label="Total Clients" value={data.total_clients.toLocaleString('en-IN')} variant="blue" />
            <MetricCard label="Transactions" value={data.total_transactions.toLocaleString('en-IN')} variant="orange" />
          </div>

          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-2xl border border-neutral-200 bg-white p-5">
              <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Monthly Revenue Trend</h3>
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={data.monthly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                  <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
                  <Area type="monotone" dataKey="revenue" stroke="#B45309" fill="#FBBF24" fillOpacity={0.4} />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="rounded-2xl border border-neutral-200 bg-white p-5">
              <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Top Clients</h3>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.top_clients} layout="vertical" margin={{ left: 60 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
                  <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                  <YAxis type="category" dataKey="client" tick={{ fontSize: 10 }} width={100} />
                  <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
                  <Bar dataKey="revenue" fill="#B45309" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="rounded-2xl border border-neutral-200 bg-white p-5">
              <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Product Mix</h3>
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie data={data.product_mix} dataKey="revenue" nameKey="product" innerRadius={50} outerRadius={90}>
                    {data.product_mix.map((_, i) => (
                      <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
                </PieChart>
              </ResponsiveContainer>
            </div>

            <div className="rounded-2xl border border-neutral-200 bg-white p-5">
              <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Quarterly Revenue</h3>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.quarterly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
                  <XAxis dataKey="quarter" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                  <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
                  <Bar dataKey="revenue" fill="#D97706" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
