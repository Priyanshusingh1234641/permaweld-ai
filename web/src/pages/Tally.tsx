import { Send } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'
import { cn } from '../lib/utils'

const PIE_COLORS = ['#B45309', '#FFF176', '#FF9800', '#F44336', '#B71C1C']

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function useApi<T>(path: string) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    setLoading(true)
    apiGet<T>(path)
      .then(setData)
      .finally(() => setLoading(false))
  }, [path])
  return { data, loading }
}

function NoDataWarning({ hint }: { hint: string }) {
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      No data yet. {hint}
    </div>
  )
}

function OverviewTab() {
  const { data, loading } = useApi<{
    health: { score: number; status: string; alerts: string[] }
    working_capital: Record<string, number>
    sales_summary: { total_revenue: number; total_clients: number; total_transactions: number }
    stock_summary: { total_products: number; oos_count: number }
    outstanding_summary: { total_outstanding: number; overdue_count: number }
    files: Record<string, boolean>
  }>('/api/tally/overview')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>

  const statusVariant = data.health.status === 'Healthy' ? 'green' : data.health.status === 'Watch' ? 'blue' : data.health.status === 'Caution' ? 'orange' : 'red'

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Business Health" value={`${data.health.score}/100 — ${data.health.status}`} variant={statusVariant} />
        <MetricCard label="Revenue" value={formatRupees(data.sales_summary.total_revenue)} variant="green" />
        <MetricCard label="Outstanding" value={formatRupees(data.outstanding_summary.total_outstanding)} variant="orange" />
        <MetricCard label="Out of Stock" value={`${data.stock_summary.oos_count} products`} variant={data.stock_summary.oos_count > 0 ? 'red' : 'green'} />
      </div>
      {data.health.alerts.length > 0 && (
        <div className="mt-4 space-y-2">
          {data.health.alerts.map((a, i) => (
            <div key={i} className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-800">
              {a}
            </div>
          ))}
        </div>
      )}
      <div className="mt-4 grid grid-cols-2 gap-3 text-sm text-neutral-600 sm:grid-cols-4">
        {Object.entries(data.files).map(([name, ok]) => (
          <div key={name} className="rounded-lg border border-neutral-200 p-3">
            {name}: <b className={ok ? 'text-green-700' : 'text-red-600'}>{ok ? 'Available' : 'Missing'}</b>
          </div>
        ))}
      </div>
    </div>
  )
}

function SalesTab() {
  const { data, loading } = useApi<{
    total_revenue: number
    total_clients: number
    total_transactions: number
    top_clients: { client: string; revenue: number }[]
    monthly: { month: string; revenue: number }[]
  }>('/api/tally/sales')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  if (data.total_transactions === 0) return <NoDataWarning hint="Export tally_sales.xlsx from Tally → Sales Register." />

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Revenue" value={formatRupees(data.total_revenue)} variant="green" />
        <MetricCard label="Clients" value={data.total_clients.toLocaleString('en-IN')} variant="blue" />
        <MetricCard label="Transactions" value={data.total_transactions.toLocaleString('en-IN')} variant="orange" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Top 10 Clients</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={data.top_clients} layout="vertical" margin={{ left: 80 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
              <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
              <YAxis type="category" dataKey="client" tick={{ fontSize: 9 }} width={120} />
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
              <Bar dataKey="revenue" fill="#1B5E20" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Monthly Revenue Trend</h3>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={data.monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
              <XAxis dataKey="month" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
              <Line type="monotone" dataKey="revenue" stroke="#B45309" strokeWidth={2} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

function StockTab() {
  const { data, loading } = useApi<{ total_products: number; oos_count: number; low_stock_count: number }>('/api/tally/stock')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  if (data.total_products === 0) return <NoDataWarning hint="Export tally_stock.xlsx from Tally → Stock Summary." />
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <MetricCard label="Products" value={data.total_products.toLocaleString('en-IN')} variant="green" />
      <MetricCard label="Out of Stock" value={`${data.oos_count}`} variant="red" />
      <MetricCard label="Low Stock" value={`${data.low_stock_count}`} variant="orange" />
    </div>
  )
}

function OutstandingTab() {
  const { data, loading } = useApi<{
    total_outstanding: number
    total_bills: number
    overdue_count: number
    critical_count: number
    top_outstanding: { client: string; amount: number }[]
    ageing: { bucket: string; count: number }[]
  }>('/api/tally/outstanding')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  if (data.total_bills === 0) return <NoDataWarning hint="Export tally_outstanding.xlsx from Tally → Bills Receivable." />

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        <MetricCard label="Outstanding" value={formatRupees(data.total_outstanding)} variant="orange" />
        <MetricCard label="Bills" value={data.total_bills.toLocaleString('en-IN')} variant="blue" />
        <MetricCard label="Overdue" value={`${data.overdue_count}`} variant="orange" />
        <MetricCard label="Critical >45d" value={`${data.critical_count}`} variant="red" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Top Outstanding Parties</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data.top_outstanding} layout="vertical" margin={{ left: 80 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
              <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
              <YAxis type="category" dataKey="client" tick={{ fontSize: 9 }} width={120} />
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
              <Bar dataKey="amount" fill="#C62828" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Ageing Analysis</h3>
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie data={data.ageing} dataKey="count" nameKey="bucket" innerRadius={50} outerRadius={90}>
                {data.ageing.map((_, i) => (
                  <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

function PurchasesTab() {
  const { data, loading } = useApi<{ total_purchases?: number; total_bills?: number; unique_vendors?: number; top_vendors?: { vendor: string; purchase: number }[] }>(
    '/api/tally/purchases'
  )
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  if (!data.total_bills) return <NoDataWarning hint="Export tally_purchases.xlsx from Tally → Purchase Register." />

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <MetricCard label="Total Purchases" value={formatRupees(data.total_purchases ?? 0)} variant="blue" />
      <MetricCard label="Vendors" value={`${data.unique_vendors ?? 0}`} variant="green" />
      <MetricCard label="Bills" value={`${data.total_bills ?? 0}`} variant="orange" />
    </div>
  )
}

function AnalyticsTab() {
  const [rates, setRates] = useState({ current: 84, next: 89 })
  const { data, loading } = useApi<{
    working_capital: Record<string, number>
    slow_movers: Record<string, unknown>[]
    fx_simulation: Record<string, unknown>
  }>(`/api/tally/analytics?current_rate=${rates.current}&new_rate=${rates.next}`)

  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  const wc = data.working_capital
  const fx = data.fx_simulation as { error?: string; cost_increase_inr?: number; margin_squeeze_pct?: number; recommendation?: string }

  return (
    <div>
      <h3 className="font-display mb-3 text-sm font-semibold text-neutral-700">Working Capital Analysis</h3>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Revenue" value={formatRupees(wc.revenue)} variant="green" />
        <MetricCard label="Purchases" value={formatRupees(wc.purchases)} variant="blue" />
        <MetricCard label="Gross Margin" value={`${wc.gross_margin_est?.toFixed(1)}%`} variant="orange" />
        <MetricCard label="Net Working Capital" value={formatRupees(wc.net_working_capital)} variant="green" />
      </div>

      <h3 className="font-display mb-3 mt-6 text-sm font-semibold text-neutral-700">FX Impact Simulator</h3>
      <div className="flex gap-4">
        <label className="text-xs text-neutral-600">
          Current USD/INR
          <input
            type="number"
            className="mt-1 block w-28 rounded-lg border border-neutral-200 px-2 py-1"
            value={rates.current}
            onChange={(e) => setRates((r) => ({ ...r, current: Number(e.target.value) }))}
          />
        </label>
        <label className="text-xs text-neutral-600">
          Simulated USD/INR
          <input
            type="number"
            className="mt-1 block w-28 rounded-lg border border-neutral-200 px-2 py-1"
            value={rates.next}
            onChange={(e) => setRates((r) => ({ ...r, next: Number(e.target.value) }))}
          />
        </label>
      </div>
      {fx.error ? (
        <p className="mt-3 text-sm text-neutral-500">{fx.error}</p>
      ) : (
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <MetricCard label="Cost Increase" value={formatRupees(fx.cost_increase_inr ?? 0)} variant="orange" />
          <MetricCard label="Margin Squeeze" value={`${(fx.margin_squeeze_pct ?? 0).toFixed(2)}%`} variant="red" />
          <MetricCard label="Recommendation" value={fx.recommendation ?? ''} variant="blue" />
        </div>
      )}

      {data.slow_movers.length > 0 && (
        <>
          <h3 className="font-display mb-3 mt-6 text-sm font-semibold text-neutral-700">Slow-Moving Stock</h3>
          <p className="text-xs text-neutral-500">{data.slow_movers.length} high-value items flagged for review.</p>
        </>
      )}
    </div>
  )
}

function AIChatTab() {
  const [messages, setMessages] = useState<{ role: string; text: string }[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const { data: qq } = useApi<{ questions: string[] }>('/api/tally/quick-questions')

  async function submit(q: string) {
    if (!q.trim() || loading) return
    const history = messages
    setMessages((m) => [...m, { role: 'user', text: q }])
    setQuery('')
    setLoading(true)
    try {
      const res = await apiPost<{ answer: string }>('/api/tally/ask', { query: q, history })
      setMessages((m) => [...m, { role: 'ai', text: res.answer }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      {messages.length === 0 && qq && (
        <div className="mb-3 flex flex-wrap gap-2">
          {qq.questions.slice(0, 5).map((q) => (
            <button
              key={q}
              onClick={() => submit(q)}
              className="rounded-full border border-brand-primary/30 bg-brand-tint px-3 py-1 text-xs text-green-800 hover:bg-brand-primary/10"
            >
              {q}
            </button>
          ))}
        </div>
      )}
      <div className="flex h-[420px] flex-col">
        <div className="flex-1 space-y-3 overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-4">
          {messages.map((m, i) => (
            <div
              key={i}
              className={cn(
                'max-w-[80%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm',
                m.role === 'user'
                  ? 'ml-auto rounded-br-md border border-brand-primary/20 bg-brand-tint text-green-900'
                  : 'rounded-bl-md border border-indigo-100 bg-gradient-to-br from-indigo-50 to-white text-neutral-800'
              )}
            >
              {m.text}
            </div>
          ))}
          {loading && <div className="rounded-2xl rounded-bl-md border border-indigo-100 bg-indigo-50 px-4 py-2.5 text-sm text-indigo-400">Thinking…</div>}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit(query)
          }}
          className="mt-3 flex gap-2"
        >
          <input
            className="flex-1 rounded-lg border border-neutral-200 px-4 py-2.5 text-sm outline-none focus:border-brand-primary"
            placeholder="Ask about Tally sales, stock, purchases…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" disabled={loading} className="flex items-center gap-2 rounded-lg bg-brand-primary px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50">
            <Send size={16} />
          </button>
        </form>
      </div>
    </div>
  )
}

export function Tally() {
  return (
    <div>
      <TopBar title="Tally Intelligence" subtitle="Live business analytics from Tally exports" />
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="sales">Sales</TabsTrigger>
          <TabsTrigger value="stock">Stock</TabsTrigger>
          <TabsTrigger value="outstanding">Outstanding</TabsTrigger>
          <TabsTrigger value="purchases">Purchases</TabsTrigger>
          <TabsTrigger value="analytics">Analytics</TabsTrigger>
          <TabsTrigger value="ai">AI Chat</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <OverviewTab />
        </TabsContent>
        <TabsContent value="sales">
          <SalesTab />
        </TabsContent>
        <TabsContent value="stock">
          <StockTab />
        </TabsContent>
        <TabsContent value="outstanding">
          <OutstandingTab />
        </TabsContent>
        <TabsContent value="purchases">
          <PurchasesTab />
        </TabsContent>
        <TabsContent value="analytics">
          <AnalyticsTab />
        </TabsContent>
        <TabsContent value="ai">
          <AIChatTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
