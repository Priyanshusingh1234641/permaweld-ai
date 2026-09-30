import { Send } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'
import { cn } from '../lib/utils'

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

function PLTab() {
  const { data, loading } = useApi<Record<string, number>>('/api/accounts/pl')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <MetricCard label="Total Revenue" value={formatRupees(data.total_revenue)} variant="green" />
      <MetricCard label="Gross Profit" value={`${formatRupees(data.gross_profit)} (${data.gp_margin?.toFixed(1)}%)`} variant="blue" />
      <MetricCard label="EBITDA" value={`${formatRupees(data.ebitda)} (${data.ebitda_margin?.toFixed(1)}%)`} variant="orange" />
      <MetricCard label="Net Profit" value={`${formatRupees(data.net_profit)} (${data.np_margin?.toFixed(1)}%)`} variant={data.net_profit >= 0 ? 'green' : 'red'} />
    </div>
  )
}

function CashFlowTab() {
  const { data, loading } = useApi<{
    total_revenue: number
    total_outstanding: number
    payment_status: { status: string; count: number }[]
    monthly_billing: { month: string; amount: number }[]
  }>('/api/accounts/cashflow')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <MetricCard label="Total Revenue" value={formatRupees(data.total_revenue)} variant="green" />
        <MetricCard label="Outstanding" value={formatRupees(data.total_outstanding)} variant="orange" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Payment Status</h3>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie data={data.payment_status} dataKey="count" nameKey="status" innerRadius={40} outerRadius={80}>
                {data.payment_status.map((_, i) => (
                  <Cell key={i} fill={['#B45309', '#E65100', '#C62828'][i % 3]} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Monthly Billing</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={data.monthly_billing}>
              <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
              <XAxis dataKey="month" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
              <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
              <Bar dataKey="amount" fill="#B45309" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

function GSTTab() {
  const { data, loading } = useApi<Record<string, number>>('/api/accounts/gst')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <MetricCard label="Karnataka Revenue" value={formatRupees(data.karnataka_rev)} variant="green" />
      <MetricCard label="Other State Revenue" value={formatRupees(data.other_state_rev)} variant="blue" />
      <MetricCard label="Total GST" value={formatRupees(data.total_gst)} variant="orange" />
      <MetricCard label="CGST" value={formatRupees(data.cgst)} variant="green" />
      <MetricCard label="SGST" value={formatRupees(data.sgst)} variant="green" />
      <MetricCard label="IGST" value={formatRupees(data.igst)} variant="blue" />
    </div>
  )
}

function WorkingCapitalTab() {
  const { data, loading } = useApi<Record<string, number>>('/api/accounts/working-capital')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <MetricCard label="Stock Value" value={formatRupees(data.stock_value)} variant="green" />
      <MetricCard label="Receivables" value={formatRupees(data.receivables)} variant="blue" />
      <MetricCard label="Net Working Capital" value={formatRupees(data.net_working_capital)} variant="orange" />
      <MetricCard label="OD Used" value={formatRupees(data.od_used)} variant="red" />
      <MetricCard label="Cash Conversion Cycle" value={`${data.cash_conversion_cycle?.toFixed(0)} days`} variant="blue" />
      <MetricCard label="Import Capital (USD)" value={`$${data.import_capital_usd?.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`} variant="green" />
    </div>
  )
}

function SalaryTab() {
  const { data, loading } = useApi<{
    emp_count: number
    monthly_total_ctc: number
    total_annual_ctc: number
    salary_pct_revenue: number
  }>('/api/accounts/salary')
  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <MetricCard label="Employees" value={data.emp_count.toLocaleString('en-IN')} variant="green" />
      <MetricCard label="Monthly CTC" value={formatRupees(data.monthly_total_ctc)} variant="blue" />
      <MetricCard label="Annual CTC" value={formatRupees(data.total_annual_ctc)} variant="orange" />
      <MetricCard label="% of Revenue" value={`${data.salary_pct_revenue?.toFixed(1)}%`} variant="green" />
    </div>
  )
}

function CAChatTab() {
  const [messages, setMessages] = useState<{ role: string; text: string }[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!query.trim() || loading) return
    const userMsg = { role: 'user', text: query }
    const history = messages
    setMessages((m) => [...m, userMsg])
    setQuery('')
    setLoading(true)
    try {
      const res = await apiPost<{ answer: string }>('/api/accounts/ask', { query: userMsg.text, history })
      setMessages((m) => [...m, { role: 'ai', text: res.answer }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex h-[500px] flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-4">
        {messages.length === 0 && <p className="text-sm text-neutral-400">Ask about P&L, cash flow, GST, or salary.</p>}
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
      <form onSubmit={handleSubmit} className="mt-3 flex gap-2">
        <input
          className="flex-1 rounded-lg border border-neutral-200 px-4 py-2.5 text-sm outline-none focus:border-brand-primary"
          placeholder="Ask the CA agent…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="submit" disabled={loading} className="flex items-center gap-2 rounded-lg bg-brand-primary px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50">
          <Send size={16} />
        </button>
      </form>
    </div>
  )
}

export function Accounts() {
  return (
    <div>
      <TopBar title="Accounts" subtitle="P&L, cash flow, GST, working capital, and salary" />
      <Tabs defaultValue="pl">
        <TabsList>
          <TabsTrigger value="pl">P&amp;L</TabsTrigger>
          <TabsTrigger value="cashflow">Cash Flow</TabsTrigger>
          <TabsTrigger value="gst">GST</TabsTrigger>
          <TabsTrigger value="wc">Working Capital</TabsTrigger>
          <TabsTrigger value="salary">Salary</TabsTrigger>
          <TabsTrigger value="ca">CA Chat</TabsTrigger>
        </TabsList>
        <TabsContent value="pl">
          <PLTab />
        </TabsContent>
        <TabsContent value="cashflow">
          <CashFlowTab />
        </TabsContent>
        <TabsContent value="gst">
          <GSTTab />
        </TabsContent>
        <TabsContent value="wc">
          <WorkingCapitalTab />
        </TabsContent>
        <TabsContent value="salary">
          <SalaryTab />
        </TabsContent>
        <TabsContent value="ca">
          <CAChatTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
