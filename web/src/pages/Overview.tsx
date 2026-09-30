import { AlertTriangle, FileClock, PackageX, Receipt, Users, Wallet } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

interface OverviewData {
  year: string
  total_revenue: number
  total_clients: number
  total_transactions: number
  total_billed: number
  total_collected: number
  pending_invoices: number
  total_tenders: number
  po_received: number
  tender_value: number
  total_outstanding: number
  out_of_stock: number
  low_stock: number
}

function formatRupees(value: number): string {
  return `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function Overview() {
  const [years, setYears] = useState<string[]>([])
  const [year, setYear] = useState<string>('')
  const [data, setData] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiGet<{ years: string[] }>('/api/overview/years').then((res) => {
      setYears(res.years)
      setYear(res.years[res.years.length - 1] ?? '')
    })
  }, [])

  useEffect(() => {
    if (!year) return
    setLoading(true)
    apiGet<OverviewData>(`/api/overview?year=${encodeURIComponent(year)}`)
      .then(setData)
      .finally(() => setLoading(false))
  }, [year])

  return (
    <div>
      <div className="flex items-center justify-between">
        <TopBar title="Business Overview" subtitle="Complete snapshot — Sales, Billing, Tender, Outstanding, Stock" />
        <select
          className="h-fit rounded-lg border border-neutral-200 bg-white px-3 py-1.5 text-sm shadow-sm transition-colors hover:border-brand-primary/40 focus:border-brand-primary focus:outline-none"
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
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard label="Total Revenue" value={formatRupees(data.total_revenue)} variant="green" icon={Wallet} />
            <MetricCard label="Total Clients" value={data.total_clients.toLocaleString('en-IN')} variant="blue" icon={Users} />
            <MetricCard label="Outstanding" value={formatRupees(data.total_outstanding)} variant="orange" icon={FileClock} />
            <MetricCard
              label="Out of Stock"
              value={`${data.out_of_stock} products`}
              variant={data.out_of_stock > 0 ? 'red' : 'green'}
              icon={PackageX}
            />
          </div>

          <div className="mt-6 rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm transition-shadow duration-300 hover:shadow-md">
            <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Billing Snapshot</h3>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart
                data={[
                  { name: 'Billed', value: data.total_billed },
                  { name: 'Collected', value: data.total_collected },
                  { name: 'Outstanding', value: data.total_outstanding },
                ]}
              >
                <defs>
                  <linearGradient id="billingBar" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#D97706" />
                    <stop offset="100%" stopColor="#B45309" />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} axisLine={{ stroke: '#e5e7eb' }} tickLine={false} />
                <YAxis
                  tick={{ fontSize: 12 }}
                  tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  formatter={(v) => formatRupees(Number(v ?? 0))}
                  contentStyle={{ borderRadius: 12, border: '1px solid #e5e7eb', boxShadow: '0 8px 24px -8px rgba(0,0,0,0.15)' }}
                  cursor={{ fill: 'rgba(180,83,9,0.05)' }}
                />
                <Bar dataKey="value" fill="url(#billingBar)" radius={[8, 8, 0, 0]} maxBarSize={90} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 text-sm text-neutral-600 sm:grid-cols-4">
            <div className="flex items-center gap-2.5 rounded-lg border border-neutral-200 bg-white p-3 shadow-sm transition-shadow hover:shadow-md">
              <Receipt size={16} className="shrink-0 text-brand-primary" />
              <span>
                Transactions: <b className="tabular-nums text-neutral-900">{data.total_transactions}</b>
              </span>
            </div>
            <div className="flex items-center gap-2.5 rounded-lg border border-neutral-200 bg-white p-3 shadow-sm transition-shadow hover:shadow-md">
              <FileClock size={16} className="shrink-0 text-brand-primary" />
              <span>
                Pending Invoices: <b className="tabular-nums text-neutral-900">{data.pending_invoices}</b>
              </span>
            </div>
            <div className="flex items-center gap-2.5 rounded-lg border border-neutral-200 bg-white p-3 shadow-sm transition-shadow hover:shadow-md">
              <Receipt size={16} className="shrink-0 text-brand-primary" />
              <span>
                Tenders: <b className="tabular-nums text-neutral-900">{data.total_tenders}</b> (PO: {data.po_received})
              </span>
            </div>
            <div className="flex items-center gap-2.5 rounded-lg border border-neutral-200 bg-white p-3 shadow-sm transition-shadow hover:shadow-md">
              <AlertTriangle size={16} className="shrink-0 text-brand-primary" />
              <span>
                Low Stock: <b className="tabular-nums text-neutral-900">{data.low_stock}</b>
              </span>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
