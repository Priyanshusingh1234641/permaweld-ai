import { useEffect, useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'

function LogVisitTab() {
  const [form, setForm] = useState({
    visit_date: new Date().toISOString().slice(0, 10),
    client_name: '', location: '', purpose: '', contact_person: '',
    discussion: '', outcome: '', next_followup_date: '', next_action: '', salesperson: '',
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/visit-tracker', form)
      setStatus({ type: 'success', text: 'Visit logged!' })
      setForm((f) => ({ ...f, client_name: '', location: '', purpose: '', discussion: '', outcome: '', next_action: '' }))
    } catch {
      setStatus({ type: 'error', text: 'Save failed' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="grid max-w-2xl grid-cols-2 gap-4">
      <div>
        <label className={labelClass}>Visit Date</label>
        <input type="date" className={inputClass} value={form.visit_date} onChange={(e) => setForm({ ...form, visit_date: e.target.value })} />
      </div>
      <div>
        <label className={labelClass}>Client Name *</label>
        <input className={inputClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
      </div>
      <div>
        <label className={labelClass}>Location</label>
        <input className={inputClass} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
      </div>
      <div>
        <label className={labelClass}>Contact Person</label>
        <input className={inputClass} value={form.contact_person} onChange={(e) => setForm({ ...form, contact_person: e.target.value })} />
      </div>
      <div className="col-span-2">
        <label className={labelClass}>Purpose</label>
        <input className={inputClass} value={form.purpose} onChange={(e) => setForm({ ...form, purpose: e.target.value })} />
      </div>
      <div className="col-span-2">
        <label className={labelClass}>Discussion</label>
        <textarea className={inputClass} rows={3} value={form.discussion} onChange={(e) => setForm({ ...form, discussion: e.target.value })} />
      </div>
      <div className="col-span-2">
        <label className={labelClass}>Outcome</label>
        <input className={inputClass} value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })} />
      </div>
      <div>
        <label className={labelClass}>Next Follow-up Date</label>
        <input type="date" className={inputClass} value={form.next_followup_date} onChange={(e) => setForm({ ...form, next_followup_date: e.target.value })} />
      </div>
      <div>
        <label className={labelClass}>Next Action</label>
        <input className={inputClass} value={form.next_action} onChange={(e) => setForm({ ...form, next_action: e.target.value })} />
      </div>
      <div className="col-span-2">
        <label className={labelClass}>Salesperson</label>
        <input className={inputClass} value={form.salesperson} onChange={(e) => setForm({ ...form, salesperson: e.target.value })} />
      </div>
      <div className="col-span-2">
        <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {saving ? 'Saving…' : 'Log Visit'}
        </button>
        {status && <p className={`mt-2 text-sm ${status.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{status.text}</p>}
      </div>
    </form>
  )
}

function AllVisitsTab() {
  const [rows, setRows] = useState<Record<string, unknown>[]>([])

  useEffect(() => {
    apiGet<{ rows: Record<string, unknown>[] }>('/api/visit-tracker').then((r) => setRows(r.rows))
  }, [])

  if (rows.length === 0) return <p className="text-sm text-neutral-500">No visits logged yet.</p>
  const columns = Object.keys(rows[0]).slice(0, 8)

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
          {rows.map((row, i) => (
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

function FollowupsDueTab() {
  const [data, setData] = useState<{ due: any[]; overdue: any[] } | null>(null)

  useEffect(() => {
    apiGet<{ due: any[]; overdue: any[] }>('/api/visit-tracker/followups-due?days=7').then(setData)
  }, [])

  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      {data.overdue.length > 0 && (
        <div className="mb-4">
          <h3 className="font-display mb-2 text-sm font-semibold text-red-700">Overdue Follow-ups</h3>
          {data.overdue.map((v, i) => (
            <div key={i} className="mb-1 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {v['Client Name']} — {v['Next Action']} (due {v['Next Follow-up Date']})
            </div>
          ))}
        </div>
      )}
      <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">Due in Next 7 Days</h3>
      {data.due.length === 0 ? (
        <p className="text-sm text-neutral-400">Nothing due.</p>
      ) : (
        data.due.map((v, i) => (
          <div key={i} className="mb-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
            {v['Client Name']} — {v['Next Action']} (due {v['Next Follow-up Date']})
          </div>
        ))
      )}
    </div>
  )
}

export function VisitTracker() {
  return (
    <div>
      <TopBar title="Visit Tracker" subtitle="Log client visits and track follow-ups" />
      <Tabs defaultValue="log">
        <TabsList>
          <TabsTrigger value="log">Log Visit</TabsTrigger>
          <TabsTrigger value="all">All Visits</TabsTrigger>
          <TabsTrigger value="followups">Follow-ups Due</TabsTrigger>
        </TabsList>
        <TabsContent value="log">
          <LogVisitTab />
        </TabsContent>
        <TabsContent value="all">
          <AllVisitsTab />
        </TabsContent>
        <TabsContent value="followups">
          <FollowupsDueTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
