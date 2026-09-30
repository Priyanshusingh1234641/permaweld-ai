import { useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiPost } from '../lib/apiClient'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'

function AnalysisResult({ text }: { text: string }) {
  return (
    <div className="mt-4 whitespace-pre-wrap rounded-2xl border border-neutral-200 bg-white p-5 text-sm leading-relaxed text-neutral-800">
      {text}
    </div>
  )
}

function TenderWinTab() {
  const [form, setForm] = useState({ client_name: '', tender_value: 0, product_type: '', competition: 'medium' })
  const [result, setResult] = useState<{ analysis: string; overall_rate: string; client_history: string } | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    try {
      const res = await apiPost<typeof result & object>('/api/predictions/tender-win', form)
      setResult(res as any)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <form onSubmit={handleSubmit} className="grid max-w-xl grid-cols-2 gap-4">
        <div className="col-span-2">
          <label className={labelClass}>Client Name</label>
          <input className={inputClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>Tender Value (Rs)</label>
          <input type="number" className={inputClass} value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </div>
        <div>
          <label className={labelClass}>Product/Service</label>
          <input className={inputClass} value={form.product_type} onChange={(e) => setForm({ ...form, product_type: e.target.value })} />
        </div>
        <div className="col-span-2">
          <label className={labelClass}>Competition</label>
          <select className={inputClass} value={form.competition} onChange={(e) => setForm({ ...form, competition: e.target.value })}>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
        </div>
        <button type="submit" disabled={loading || !form.client_name} className="col-span-2 rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {loading ? 'Analyzing…' : 'Predict Win Probability'}
        </button>
      </form>
      {result && <AnalysisResult text={result.analysis} />}
    </div>
  )
}

function CashFlowTab() {
  const [monthsAhead, setMonthsAhead] = useState(1)
  const [result, setResult] = useState<{ prediction: string } | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    try {
      setResult(await apiPost('/api/predictions/cash-flow', { months_ahead: monthsAhead }))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <form onSubmit={handleSubmit} className="flex max-w-xl items-end gap-4">
        <div className="flex-1">
          <label className={labelClass}>Months Ahead</label>
          <input type="number" min={1} max={12} className={inputClass} value={monthsAhead} onChange={(e) => setMonthsAhead(Number(e.target.value))} />
        </div>
        <button type="submit" disabled={loading} className="rounded-lg bg-brand-primary px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {loading ? 'Analyzing…' : 'Predict Cash Flow'}
        </button>
      </form>
      {result && <AnalysisResult text={result.prediction} />}
    </div>
  )
}

function PricingTab() {
  const [form, setForm] = useState({ client_name: '', service_type: '', scope_details: '', target_margin: 30 })
  const [result, setResult] = useState<{ suggestion: string } | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    try {
      setResult(await apiPost('/api/predictions/pricing', form))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <form onSubmit={handleSubmit} className="grid max-w-xl grid-cols-2 gap-4">
        <div className="col-span-2">
          <label className={labelClass}>Client Name</label>
          <input className={inputClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>Service Type</label>
          <input className={inputClass} value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>Target Margin %</label>
          <input type="number" className={inputClass} value={form.target_margin} onChange={(e) => setForm({ ...form, target_margin: Number(e.target.value) })} />
        </div>
        <div className="col-span-2">
          <label className={labelClass}>Scope Details</label>
          <textarea className={inputClass} rows={3} value={form.scope_details} onChange={(e) => setForm({ ...form, scope_details: e.target.value })} />
        </div>
        <button type="submit" disabled={loading || !form.client_name} className="col-span-2 rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {loading ? 'Analyzing…' : 'Suggest Pricing'}
        </button>
      </form>
      {result && <AnalysisResult text={result.suggestion} />}
    </div>
  )
}

export function Predictions() {
  return (
    <div>
      <TopBar title="Predictions" subtitle="AI-powered tender win, cash flow, and pricing predictions" />
      <Tabs defaultValue="tender">
        <TabsList>
          <TabsTrigger value="tender">Tender Win</TabsTrigger>
          <TabsTrigger value="cashflow">Cash Flow</TabsTrigger>
          <TabsTrigger value="pricing">Best Pricing</TabsTrigger>
        </TabsList>
        <TabsContent value="tender">
          <TenderWinTab />
        </TabsContent>
        <TabsContent value="cashflow">
          <CashFlowTab />
        </TabsContent>
        <TabsContent value="pricing">
          <PricingTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
