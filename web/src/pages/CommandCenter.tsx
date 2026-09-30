import { useEffect, useState } from 'react'
import { MetricCard } from '../components/MetricCard'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet } from '../lib/apiClient'

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function DailyBriefingTab() {
  const [data, setData] = useState<any>(null)
  const [refreshing, setRefreshing] = useState(false)

  function refresh(force = false) {
    if (force) setRefreshing(true)
    apiFetch(`/api/command-center/daily-briefing${force ? '?force_refresh=true' : ''}`)
      .then((r) => r.json())
      .then(setData)
      .finally(() => setRefreshing(false))
  }
  useEffect(() => refresh(false), [])

  if (!data) return <p className="text-sm text-neutral-500">Generating today's briefing…</p>

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <div className="grid flex-1 grid-cols-2 gap-3 sm:grid-cols-2">
          <MetricCard label="Critical Alerts" value={`${data.critical_count}`} variant={data.critical_count > 0 ? 'red' : 'green'} />
          <MetricCard label="High Priority" value={`${data.high_count}`} variant={data.high_count > 0 ? 'orange' : 'green'} />
        </div>
        <button onClick={() => refresh(true)} disabled={refreshing} className="ml-4 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50 disabled:opacity-50">
          {refreshing ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      <div className="whitespace-pre-wrap rounded-2xl border border-neutral-200 bg-white p-5 text-sm leading-relaxed text-neutral-800">
        {data.ai_summary}
      </div>

      {data.top_actions?.length > 0 && (
        <div className="mt-4">
          <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">Top Actions</h3>
          <div className="space-y-2">
            {data.top_actions.map((a: any, i: number) => (
              <div key={i} className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
                <span className="mr-2 rounded-full bg-white/60 px-2 py-0.5 text-xs font-semibold">{a.priority}</span>
                {a.action}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function DollarIntelligenceTab() {
  const [data, setData] = useState<any>(null)
  useEffect(() => {
    apiGet('/api/command-center/dollar').then(setData)
  }, [])

  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="USD/INR (Live)" value={`₹${data.current_rate}`} variant="green" />
        <MetricCard label="Change vs Last Year" value={data.change_1_year} variant={data.change_1_year?.startsWith('+') ? 'red' : 'green'} />
        <MetricCard label="Change vs Last Month" value={data.change_1_month} variant={data.change_1_month?.startsWith('+') ? 'orange' : 'green'} />
      </div>
      {data.alert && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <b>{data.trend === 'UP' ? 'Rising' : 'Falling'} Dollar Alert:</b> {data.recommendation}
        </div>
      )}
      <p className="mt-4 text-xs text-neutral-400">Impact per $10,000 order vs last year: {formatRupees((data.current_rate - 84.78) * 10000)}</p>
    </div>
  )
}

export function CommandCenter() {
  return (
    <div>
      <TopBar title="AI Command Center" subtitle="Daily briefing and dollar-rate intelligence, powered by multi-agent analysis" />
      <Tabs defaultValue="briefing">
        <TabsList>
          <TabsTrigger value="briefing">Daily Briefing</TabsTrigger>
          <TabsTrigger value="dollar">Dollar Intelligence</TabsTrigger>
        </TabsList>
        <TabsContent value="briefing">
          <DailyBriefingTab />
        </TabsContent>
        <TabsContent value="dollar">
          <DollarIntelligenceTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
