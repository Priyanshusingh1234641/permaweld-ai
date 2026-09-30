import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

const PIE_COLORS = ['#B45309', '#D97706', '#FBBF24', '#1565C0']

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function useYears() {
  const [years, setYears] = useState<string[]>([])
  useEffect(() => {
    apiGet<{ years: string[] }>('/api/sales/years').then((r) => setYears(r.years))
  }, [])
  return years
}

function YearComparisonTab({ years }: { years: string[] }) {
  const [year1, setYear1] = useState('')
  const [year2, setYear2] = useState('')
  const [data, setData] = useState<any>(null)

  useEffect(() => {
    if (years.length >= 2) {
      setYear1(years[years.length - 2])
      setYear2(years[years.length - 1])
    }
  }, [years])

  useEffect(() => {
    if (!year1 || !year2) return
    apiGet(`/api/analytics/year-comparison?year1=${year1}&year2=${year2}`).then(setData)
  }, [year1, year2])

  return (
    <div>
      <div className="mb-4 flex gap-3">
        <select className="rounded-lg border border-neutral-200 px-3 py-1.5 text-sm" value={year1} onChange={(e) => setYear1(e.target.value)}>
          {years.map((y) => (
            <option key={y} value={y}>{y}</option>
          ))}
        </select>
        <span className="self-center text-sm text-neutral-500">vs</span>
        <select className="rounded-lg border border-neutral-200 px-3 py-1.5 text-sm" value={year2} onChange={(e) => setYear2(e.target.value)}>
          {years.map((y) => (
            <option key={y} value={y}>{y}</option>
          ))}
        </select>
      </div>
      {data?.error ? (
        <p className="text-sm text-neutral-500">{data.error}</p>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <MetricCard label="Revenue" value={formatRupees(data.revenue2)} delta={`${data.revenue_growth_pct >= 0 ? '+' : ''}${data.revenue_growth_pct}% vs ${year1}`} deltaDirection={data.revenue_growth_pct >= 0 ? 'up' : 'down'} variant="green" />
            <MetricCard label="Clients" value={`${data.clients2}`} delta={`${data.client_growth_pct >= 0 ? '+' : ''}${data.client_growth_pct}% vs ${year1}`} deltaDirection={data.client_growth_pct >= 0 ? 'up' : 'down'} variant="blue" />
            <MetricCard label="New / Lost / Retained" value={`${data.new_clients} / ${data.lost_clients} / ${data.retained_clients}`} variant="orange" />
          </div>
          <div className="mt-6 rounded-2xl border border-neutral-200 bg-white p-5">
            <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Monthly Revenue Comparison</h3>
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={data.monthly_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
                <Bar dataKey="year1" name={year1} fill="#90A4AE" radius={[4, 4, 0, 0]} />
                <Bar dataKey="year2" name={year2} fill="#B45309" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      ) : (
        <p className="text-sm text-neutral-500">Loading…</p>
      )}
    </div>
  )
}

function GrowthTab({ years }: { years: string[] }) {
  const [year, setYear] = useState('')
  const [data, setData] = useState<any>(null)

  useEffect(() => {
    if (years.length) setYear(years[years.length - 1])
  }, [years])

  useEffect(() => {
    if (!year) return
    apiGet(`/api/analytics/growth?year=${year}`).then(setData)
  }, [year])

  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <select className="mb-4 rounded-lg border border-neutral-200 px-3 py-1.5 text-sm" value={year} onChange={(e) => setYear(e.target.value)}>
        {years.map((y) => (
          <option key={y} value={y}>{y}</option>
        ))}
      </select>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Best Month" value={`${data.best_month?.month} (${formatRupees(data.best_month?.revenue)})`} variant="green" />
        <MetricCard label="Worst Month" value={`${data.worst_month?.month} (${formatRupees(data.worst_month?.revenue)})`} variant="red" />
        <MetricCard label="Monthly Avg" value={formatRupees(data.monthly_avg)} variant="blue" />
      </div>
      <div className="mt-6 rounded-2xl border border-neutral-200 bg-white p-5">
        <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Cumulative Revenue</h3>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={data.monthly}>
            <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
            <XAxis dataKey="month" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
            <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
            <Line type="monotone" dataKey="cumulative" stroke="#B45309" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

function SeasonalTab({ years }: { years: string[] }) {
  const [year, setYear] = useState('')
  const [data, setData] = useState<any>(null)

  useEffect(() => {
    if (years.length) setYear(years[years.length - 1])
  }, [years])

  useEffect(() => {
    if (!year) return
    apiGet(`/api/analytics/seasonal?year=${year}`).then(setData)
  }, [year])

  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <select className="mb-4 rounded-lg border border-neutral-200 px-3 py-1.5 text-sm" value={year} onChange={(e) => setYear(e.target.value)}>
        {years.map((y) => (
          <option key={y} value={y}>{y}</option>
        ))}
      </select>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <MetricCard label="Peak Month" value={`${data.peak_month?.month} (${formatRupees(data.peak_month?.revenue)})`} variant="green" />
        <MetricCard label="Low Month" value={`${data.low_month?.month} (${formatRupees(data.low_month?.revenue)})`} variant="orange" />
      </div>
      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Monthly Revenue Pattern</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={data.months}>
              <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} angle={-35} textAnchor="end" height={60} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
              <Bar dataKey="total_revenue" fill="#1B5E20" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Revenue by Quarter</h3>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie data={data.quarters} dataKey="revenue" nameKey="quarter" innerRadius={50} outerRadius={90}>
                {data.quarters.map((_: unknown, i: number) => (
                  <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

export function Analytics() {
  const years = useYears()
  return (
    <div>
      <TopBar title="Analytics" subtitle="Year comparison, growth trends, and seasonal patterns" />
      <Tabs defaultValue="year">
        <TabsList>
          <TabsTrigger value="year">Year Comparison</TabsTrigger>
          <TabsTrigger value="growth">Growth Dashboard</TabsTrigger>
          <TabsTrigger value="seasonal">Seasonal Trends</TabsTrigger>
        </TabsList>
        <TabsContent value="year">
          <YearComparisonTab years={years} />
        </TabsContent>
        <TabsContent value="growth">
          <GrowthTab years={years} />
        </TabsContent>
        <TabsContent value="seasonal">
          <SeasonalTab years={years} />
        </TabsContent>
      </Tabs>
    </div>
  )
}
