import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function RevenueTab() {
  const [data, setData] = useState<any>(null)
  useEffect(() => {
    apiGet('/api/forecasting/revenue').then(setData)
  }, [])
  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Next Month Forecast" value={formatRupees(data.forecast)} variant="green" />
        <MetricCard label="Confidence" value={data.confidence} variant={data.confidence === 'Low' ? 'orange' : 'blue'} />
        <MetricCard label="Trend" value={data.trend} variant="blue" />
      </div>
      {data.confidence === 'Low' && (
        <p className="mt-3 text-sm text-neutral-500">Need at least 3 months of data in permaweld.db for a reliable forecast — currently limited.</p>
      )}
      {data.monthly_data?.length > 0 && (
        <div className="mt-6 rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Monthly Revenue</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data.monthly_data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
              <Bar dataKey="revenue" fill="#B45309" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}

function DemandTab() {
  const [rows, setRows] = useState<Record<string, unknown>[]>([])
  useEffect(() => {
    apiGet<{ rows: Record<string, unknown>[] }>('/api/forecasting/demand').then((r) => setRows(r.rows))
  }, [])
  if (rows.length === 0) return <p className="text-sm text-neutral-500">No demand data available.</p>
  const columns = Object.keys(rows[0])

  return (
    <div className="overflow-x-auto rounded-xl border border-neutral-200">
      <table className="w-full text-left text-xs">
        <thead className="bg-brand-tint">
          <tr>
            {columns.map((c) => (
              <th key={c} className="px-3 py-2 font-medium text-neutral-600">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 100).map((row, i) => (
            <tr key={i} className="border-t border-neutral-100">
              {columns.map((c) => (
                <td key={c} className="px-3 py-1.5 text-neutral-700">{String(row[c] ?? '')}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function RisksTab() {
  const [risks, setRisks] = useState<{ category: string; level: string; risk: string; impact: string; mitigation: string }[]>([])
  useEffect(() => {
    apiGet<{ risks: typeof risks }>('/api/forecasting/risks').then((r) => setRisks(r.risks))
  }, [])
  if (risks.length === 0) return <p className="text-sm text-neutral-500">No significant risks detected.</p>

  return (
    <div className="space-y-3">
      {risks.map((r, i) => (
        <div key={i} className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm">
          <div className="mb-1 flex items-center gap-2">
            <span className="font-semibold text-red-800">{r.category}</span>
            <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-700">{r.level}</span>
          </div>
          <p className="text-red-800">{r.risk}</p>
          <p className="mt-1 text-xs text-red-600">Impact: {r.impact}</p>
          <p className="mt-1 text-xs text-red-600">Mitigation: {r.mitigation}</p>
        </div>
      ))}
    </div>
  )
}

export function Forecasting() {
  return (
    <div>
      <TopBar title="Forecasting" subtitle="Revenue trend, SKU demand, and business risk analysis" />
      <Tabs defaultValue="revenue">
        <TabsList>
          <TabsTrigger value="revenue">Revenue Forecast</TabsTrigger>
          <TabsTrigger value="demand">Stock Demand</TabsTrigger>
          <TabsTrigger value="risks">Business Risks</TabsTrigger>
        </TabsList>
        <TabsContent value="revenue">
          <RevenueTab />
        </TabsContent>
        <TabsContent value="demand">
          <DemandTab />
        </TabsContent>
        <TabsContent value="risks">
          <RisksTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
