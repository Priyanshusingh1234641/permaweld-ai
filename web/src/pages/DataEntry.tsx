import { useEffect, useState } from 'react'
import { ClientCombobox } from '../components/ClientCombobox'
import { GstBreakdown } from '../components/GstBreakdown'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'
import { type DataEntryMeta, useDataEntryMeta } from '../lib/useDataEntryMeta'
import { useAuthStore } from '../store/authStore'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className={labelClass}>{label}</label>
      {children}
    </div>
  )
}

function StatusMessage({ status }: { status: { type: 'success' | 'error'; text: string } | null }) {
  if (!status) return null
  return (
    <p className={`mt-3 text-sm ${status.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{status.text}</p>
  )
}

function DuplicateAlert({ found, messages }: { found: boolean; messages: string[] }) {
  if (messages.length === 0 && !found) return null
  if (!found) {
    return <p className="mb-3 rounded-lg bg-green-50 px-3 py-2 text-xs text-green-700">✅ No duplicate found — safe to enter!</p>
  }
  return (
    <div className="mb-3 space-y-1">
      {messages.map((m, i) => (
        <p key={i} className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700">⚠️ Possible Duplicate: {m}</p>
      ))}
    </div>
  )
}

// Debounced duplicate check — mirrors login_dashboard.py's live "check
// duplicate" widgets that re-query on every keystroke via Streamlit reruns.
function useDuplicateCheck(path: string, params: Record<string, string>, enabled: boolean) {
  const [result, setResult] = useState<{ found: boolean; messages: string[] } | null>(null)

  useEffect(() => {
    if (!enabled) {
      setResult(null)
      return
    }
    const handle = setTimeout(() => {
      const qs = new URLSearchParams(params).toString()
      apiGet<{ found: boolean; messages: string[] }>(`${path}?${qs}`)
        .then(setResult)
        .catch(() => setResult(null))
    }, 400)
    return () => clearTimeout(handle)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, enabled, ...Object.values(params)])

  return result
}

function SalesEntryForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = useState({
    date: new Date().toISOString().slice(0, 10),
    client_name: '',
    entry_type: 'Product',
    product: '',
    voucher_no: '',
    salesperson: '',
    narration: '',
    quantity: 1,
    rate: 0,
    state: 'Karnataka',
    gst_pct: 18,
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  const dup = useDuplicateCheck(
    '/api/data-entry/check-duplicate/sales',
    { voucher_no: form.voucher_no, client_name: form.client_name, entry_date: form.date },
    Boolean(form.voucher_no || form.client_name)
  )

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      const res = await apiPost<{ grand_total: number }>('/api/data-entry/sales', form)
      setStatus({ type: 'success', text: `Saved! Grand Total: ₹${res.grand_total.toLocaleString('en-IN')}` })
      setForm((f) => ({ ...f, client_name: '', product: '', voucher_no: '', narration: '', quantity: 1, rate: 0 }))
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  const value = form.quantity * form.rate

  return (
    <form onSubmit={handleSubmit} className="max-w-2xl">
      {dup && <DuplicateAlert found={dup.found} messages={dup.messages} />}
      <div className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="se-clients" className={inputClass} clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="Type">
          <select className={inputClass} value={form.entry_type} onChange={(e) => setForm({ ...form, entry_type: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Product/Consignee">
          <input className={inputClass} value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
        </Field>
        <Field label="Voucher No">
          <input className={inputClass} value={form.voucher_no} onChange={(e) => setForm({ ...form, voucher_no: e.target.value })} />
        </Field>
        <Field label="Salesperson">
          <select className={inputClass} value={form.salesperson} onChange={(e) => setForm({ ...form, salesperson: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.salesperson_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <Field label="Narration/Location">
          <input className={inputClass} value={form.narration} onChange={(e) => setForm({ ...form, narration: e.target.value })} />
        </Field>
        <Field label="Quantity">
          <input type="number" step="0.5" className={inputClass} value={form.quantity} onChange={(e) => setForm({ ...form, quantity: Number(e.target.value) })} />
        </Field>
        <Field label="Rate (Rs)">
          <input type="number" step="100" className={inputClass} value={form.rate} onChange={(e) => setForm({ ...form, rate: Number(e.target.value) })} />
        </Field>
        <Field label="State">
          <select className={inputClass} value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })}>
            {meta.states.map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="GST %">
          <input type="number" step="0.5" min={0} max={28} className={inputClass} value={form.gst_pct} onChange={(e) => setForm({ ...form, gst_pct: Number(e.target.value) })} />
        </Field>
      </div>

      <h4 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wide text-neutral-500">GST Calculation</h4>
      <GstBreakdown value={value} state={form.state} gstPct={form.gst_pct} />

      <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
        {saving ? 'Saving…' : 'Save Sales Entry'}
      </button>
      <StatusMessage status={status} />
    </form>
  )
}

function BillingEntryForm({ meta }: { meta: DataEntryMeta }) {
  const today = new Date().toISOString().slice(0, 10)
  const [form, setForm] = useState({
    date: today,
    job_from: today,
    job_to: today,
    client_name: '',
    po_no: '',
    centre: '',
    invoice_no: '',
    amount: 0,
    service_type: '',
    executed_by: '',
    days: 1,
    payment_status: 'Pending',
    payment_received_date: today,
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  const dup = useDuplicateCheck(
    '/api/data-entry/check-duplicate/billing',
    { invoice_no: form.invoice_no, client_name: form.client_name },
    Boolean(form.invoice_no || form.client_name)
  )

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/data-entry/billing', form)
      setStatus({ type: 'success', text: `Billing saved! ${form.client_name} — ₹${form.amount.toLocaleString('en-IN')}` })
      setForm((f) => ({ ...f, client_name: '', po_no: '', invoice_no: '', amount: 0 }))
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="max-w-2xl">
      {dup && <DuplicateAlert found={dup.found} messages={dup.messages} />}
      <div className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Company Name *">
          <ClientCombobox id="be-clients" className={inputClass} clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="PO No">
          <input className={inputClass} value={form.po_no} onChange={(e) => setForm({ ...form, po_no: e.target.value })} />
        </Field>
        <Field label="Centre">
          <input className={inputClass} value={form.centre} onChange={(e) => setForm({ ...form, centre: e.target.value })} />
        </Field>
        <Field label="Invoice No *">
          <input className={inputClass} value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
        </Field>
        <Field label="Amount (without tax)">
          <input type="number" step="1000" className={inputClass} value={form.amount} onChange={(e) => setForm({ ...form, amount: Number(e.target.value) })} />
        </Field>
        <Field label="Job From">
          <input type="date" className={inputClass} value={form.job_from} onChange={(e) => setForm({ ...form, job_from: e.target.value })} />
        </Field>
        <Field label="Job To">
          <input type="date" className={inputClass} value={form.job_to} onChange={(e) => setForm({ ...form, job_to: e.target.value })} />
        </Field>
        <Field label="Type of Service">
          <input className={inputClass} value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
        </Field>
        <Field label="Job Executed By">
          <input className={inputClass} value={form.executed_by} onChange={(e) => setForm({ ...form, executed_by: e.target.value })} />
        </Field>
        <Field label="No. of Days">
          <input type="number" className={inputClass} value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })} />
        </Field>
        <Field label="Payment Status">
          <select className={inputClass} value={form.payment_status} onChange={(e) => setForm({ ...form, payment_status: e.target.value })}>
            {meta.payment_status_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        {form.payment_status === 'Received' && (
          <Field label="Payment Received Date">
            <input type="date" className={inputClass} value={form.payment_received_date} onChange={(e) => setForm({ ...form, payment_received_date: e.target.value })} />
          </Field>
        )}
      </div>
      <div className="mt-4">
        <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {saving ? 'Saving…' : 'Save Billing Entry'}
        </button>
        <StatusMessage status={status} />
      </div>
    </form>
  )
}

function TenderEntryForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = useState({
    date: new Date().toISOString().slice(0, 10),
    client_name: '',
    entry_type: 'Service',
    product: '',
    tender_value: 0,
    ref_no: '',
    quantity: 1,
    po_status: 'Enquiry',
    po_number: '',
    po_date: new Date().toISOString().slice(0, 10),
    employee: '',
    notes: '',
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  const dup = useDuplicateCheck(
    '/api/data-entry/check-duplicate/tender',
    { client_name: form.client_name, ref_no: form.ref_no },
    Boolean(form.client_name || form.ref_no)
  )

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/data-entry/tender', form)
      setStatus({ type: 'success', text: `Tender saved! ${form.client_name} — ₹${form.tender_value.toLocaleString('en-IN')}` })
      setForm((f) => ({ ...f, client_name: '', product: '', tender_value: 0, ref_no: '', notes: '' }))
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="max-w-2xl">
      {dup && <DuplicateAlert found={dup.found} messages={dup.messages} />}
      <div className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="te-clients" className={inputClass} clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="Type">
          <select className={inputClass} value={form.entry_type} onChange={(e) => setForm({ ...form, entry_type: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Product/Service">
          <input className={inputClass} value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
        </Field>
        <Field label="Tender Value (Rs) *">
          <input type="number" step="10000" className={inputClass} value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </Field>
        <Field label="Ref No">
          <input className={inputClass} value={form.ref_no} onChange={(e) => setForm({ ...form, ref_no: e.target.value })} />
        </Field>
        <Field label="Quantity">
          <input type="number" className={inputClass} value={form.quantity} onChange={(e) => setForm({ ...form, quantity: Number(e.target.value) })} />
        </Field>
        <Field label="PO Status">
          <select className={inputClass} value={form.po_status} onChange={(e) => setForm({ ...form, po_status: e.target.value })}>
            {meta.po_status_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <Field label="PO Number">
          <input className={inputClass} value={form.po_number} onChange={(e) => setForm({ ...form, po_number: e.target.value })} />
        </Field>
        <Field label="PO Date">
          <input type="date" className={inputClass} value={form.po_date} onChange={(e) => setForm({ ...form, po_date: e.target.value })} />
        </Field>
        <Field label="Employee">
          <select className={inputClass} value={form.employee} onChange={(e) => setForm({ ...form, employee: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.employee_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <div className="col-span-2">
          <Field label="Notes">
            <input className={inputClass} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          </Field>
        </div>
      </div>
      <div className="mt-4">
        <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {saving ? 'Saving…' : 'Save Tender Entry'}
        </button>
        <StatusMessage status={status} />
      </div>
    </form>
  )
}

function StockInForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = useState({
    date: new Date().toISOString().slice(0, 10),
    category: '', product: '', pack: '', qty_received: 1, supplier: '', invoice_no: '', remarks: '',
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const [summary, setSummary] = useState<{ categories: Record<string, { total_bal: number }> } | null>(null)
  const [showSummary, setShowSummary] = useState(false)

  useEffect(() => {
    apiGet<{ categories: Record<string, { total_bal: number }> }>('/api/stock/summary').then(setSummary).catch(() => {})
  }, [])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/data-entry/stock-in', form)
      setStatus({ type: 'success', text: `Stock in saved! ${form.product} — ${form.qty_received} units` })
      setForm((f) => ({ ...f, product: '', pack: '', qty_received: 1, supplier: '', invoice_no: '', remarks: '' }))
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-2xl">
      <button type="button" onClick={() => setShowSummary((s) => !s)} className="mb-4 text-xs font-medium text-brand-primary">
        {showSummary ? '▾' : '▸'} Current Stock Summary
      </button>
      {showSummary && summary && (
        <div className="mb-4 grid grid-cols-4 gap-2">
          {Object.entries(summary.categories ?? {}).map(([cat, info]) => (
            <div key={cat} className="rounded-lg border border-neutral-200 bg-white p-2 text-center text-xs shadow-sm">
              <div className="font-semibold text-neutral-700">{cat}</div>
              <div className="tabular-nums text-neutral-500">Bal: {info.total_bal.toFixed(0)}</div>
            </div>
          ))}
        </div>
      )}
      <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Category">
          <select className={inputClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.category_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <Field label="Product *">
          <input className={inputClass} value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
        </Field>
        <Field label="Pack">
          <input className={inputClass} value={form.pack} onChange={(e) => setForm({ ...form, pack: e.target.value })} />
        </Field>
        <Field label="Qty Received *">
          <input type="number" step="0.5" className={inputClass} value={form.qty_received} onChange={(e) => setForm({ ...form, qty_received: Number(e.target.value) })} />
        </Field>
        <Field label="Supplier">
          <input className={inputClass} value={form.supplier} onChange={(e) => setForm({ ...form, supplier: e.target.value })} />
        </Field>
        <Field label="Invoice No">
          <input className={inputClass} value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
        </Field>
        <Field label="Remarks">
          <input className={inputClass} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
            {saving ? 'Saving…' : 'Save Stock In'}
          </button>
          <StatusMessage status={status} />
        </div>
      </form>
    </div>
  )
}

function StockDispatchForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = useState({
    date: new Date().toISOString().slice(0, 10),
    category: '', product: '', client_name: '', place: '', qty_dispatched: 1,
    invoice_no: '', courier: '', docket_no: '', remarks: '',
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/data-entry/stock-dispatch', form)
      setStatus({ type: 'success', text: `Dispatch saved! ${form.product} — ${form.qty_dispatched} units to ${form.client_name}` })
      setForm((f) => ({ ...f, product: '', client_name: '', place: '', qty_dispatched: 1, invoice_no: '', courier: '', docket_no: '', remarks: '' }))
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="grid max-w-2xl grid-cols-2 gap-4">
      <Field label="Date">
        <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
      </Field>
      <Field label="Category">
        <select className={inputClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
          <option value="">-- Select --</option>
          {meta.category_options.map((o) => <option key={o}>{o}</option>)}
        </select>
      </Field>
      <Field label="Product *">
        <input className={inputClass} value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
      </Field>
      <Field label="Client *">
        <ClientCombobox id="sd-clients" className={inputClass} clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
      </Field>
      <Field label="Place">
        <input className={inputClass} value={form.place} onChange={(e) => setForm({ ...form, place: e.target.value })} />
      </Field>
      <Field label="Qty Dispatched *">
        <input type="number" step="0.5" className={inputClass} value={form.qty_dispatched} onChange={(e) => setForm({ ...form, qty_dispatched: Number(e.target.value) })} />
      </Field>
      <Field label="Invoice No">
        <input className={inputClass} value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
      </Field>
      <Field label="Courier">
        <input className={inputClass} value={form.courier} onChange={(e) => setForm({ ...form, courier: e.target.value })} />
      </Field>
      <Field label="Docket No">
        <input className={inputClass} value={form.docket_no} onChange={(e) => setForm({ ...form, docket_no: e.target.value })} />
      </Field>
      <div className="col-span-2">
        <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
          {saving ? 'Saving…' : 'Save Dispatch'}
        </button>
        <StatusMessage status={status} />
      </div>
    </form>
  )
}

interface SubmissionRow {
  'Client Name'?: string
  'Tender Ref'?: string
  'Submission Status'?: string
  'On Time'?: string
  [key: string]: unknown
}

function TenderSubmissionForm({ meta }: { meta: DataEntryMeta }) {
  const today = new Date().toISOString().slice(0, 10)
  const [form, setForm] = useState({
    submission_date: today, client_name: '', tender_ref: '', tender_title: '',
    tender_value: 0, deadline: today, submission_status: 'Submitted', submission_mode: 'Online Portal',
    submitted_by: '', remarks: '',
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const [view, setView] = useState<{
    rows: SubmissionRow[]
    stats: { total: number; submitted: number; pending: number; on_time: number }
    upcoming: { client_name: string; tender_ref: string; deadline: string; days_left: number }[]
  } | null>(null)

  function refreshView() {
    apiGet<typeof view>('/api/data-entry/tender-submissions').then(setView)
  }
  useEffect(refreshView, [])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/data-entry/tender-submission', form)
      setStatus({ type: 'success', text: `Submission logged for ${form.client_name}` })
      setForm((f) => ({ ...f, client_name: '', tender_ref: '', tender_title: '', tender_value: 0, remarks: '' }))
      refreshView()
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-4xl">
      {view && view.upcoming.length > 0 && (
        <div className="mb-4 space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">⏰ Upcoming Deadlines (Next 7 Days)</p>
          {view.upcoming.map((u, i) => (
            <p key={i} className={`rounded-lg px-3 py-2 text-xs ${u.days_left <= 2 ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-700'}`}>
              ⏰ <b>{u.client_name}</b> — {u.tender_ref} — Deadline: {u.deadline} ({u.days_left} day{u.days_left !== 1 ? 's' : ''} left)
            </p>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid max-w-2xl grid-cols-2 gap-4">
        <Field label="Submission Date">
          <input type="date" className={inputClass} value={form.submission_date} onChange={(e) => setForm({ ...form, submission_date: e.target.value })} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="ts-clients" className={inputClass} clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="Tender Ref">
          <input className={inputClass} value={form.tender_ref} onChange={(e) => setForm({ ...form, tender_ref: e.target.value })} />
        </Field>
        <Field label="Tender Title">
          <input className={inputClass} value={form.tender_title} onChange={(e) => setForm({ ...form, tender_title: e.target.value })} />
        </Field>
        <Field label="Tender Value (Rs)">
          <input type="number" className={inputClass} value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </Field>
        <Field label="Deadline">
          <input type="date" className={inputClass} value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} />
        </Field>
        <Field label="Submission Status">
          <select className={inputClass} value={form.submission_status} onChange={(e) => setForm({ ...form, submission_status: e.target.value })}>
            {meta.submission_status_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <Field label="Submission Mode">
          <select className={inputClass} value={form.submission_mode} onChange={(e) => setForm({ ...form, submission_mode: e.target.value })}>
            {meta.submission_mode_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <Field label="Submitted By">
          <input className={inputClass} value={form.submitted_by} onChange={(e) => setForm({ ...form, submitted_by: e.target.value })} />
        </Field>
        <Field label="Remarks">
          <input className={inputClass} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
            {saving ? 'Saving…' : 'Log Submission'}
          </button>
          <StatusMessage status={status} />
        </div>
      </form>

      {view && (
        <div className="mt-8">
          <h4 className="mb-3 text-sm font-semibold text-neutral-700">All Submissions</h4>
          <div className="mb-4 grid grid-cols-4 gap-2">
            <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
              <div className="text-lg font-semibold tabular-nums text-neutral-800">{view.stats.total}</div>
              <div className="text-xs text-neutral-500">Total</div>
            </div>
            <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
              <div className="text-lg font-semibold tabular-nums text-green-700">{view.stats.submitted}</div>
              <div className="text-xs text-neutral-500">Submitted</div>
            </div>
            <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
              <div className="text-lg font-semibold tabular-nums text-amber-700">{view.stats.pending}</div>
              <div className="text-xs text-neutral-500">Pending</div>
            </div>
            <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
              <div className="text-lg font-semibold tabular-nums text-neutral-800">{view.stats.on_time}</div>
              <div className="text-xs text-neutral-500">On Time</div>
            </div>
          </div>
          {view.rows.length === 0 ? (
            <p className="text-sm text-neutral-500">No submissions logged yet.</p>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-neutral-200 shadow-sm">
              <table className="w-full text-sm">
                <thead className="bg-neutral-50 text-left text-xs uppercase tracking-wide text-neutral-500">
                  <tr>
                    {Object.keys(view.rows[0]).map((c) => (
                      <th key={c} className="whitespace-nowrap px-3 py-2">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {view.rows.map((row, i) => (
                    <tr key={i} className="border-t border-neutral-100 hover:bg-neutral-50">
                      {Object.keys(view.rows[0]).map((c) => (
                        <td key={c} className="tabular-nums whitespace-nowrap px-3 py-2 text-neutral-700">{String(row[c] ?? '')}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function OutstandingUpdateForm({ meta }: { meta: DataEntryMeta }) {
  const [clientOptions, setClientOptions] = useState<string[]>([])
  const [pending, setPending] = useState<{ client: string; amount: number }[]>([])
  const [form, setForm] = useState({
    payment_date: new Date().toISOString().slice(0, 10),
    client_name: '', invoice_no: '', amount_received: 0, payment_mode: '', transaction_no: '', remarks: '',
  })
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  function refreshLists() {
    apiGet<{ clients: string[] }>('/api/data-entry/client-list-for-outstanding').then((r) => setClientOptions(r.clients))
    apiGet<{ pending: { client: string; amount: number }[] }>('/api/data-entry/outstanding-summary').then((r) => setPending(r.pending))
  }
  useEffect(refreshLists, [])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!form.client_name) {
      setStatus({ type: 'error', text: 'Client is required!' })
      return
    }
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/data-entry/outstanding-update', form)
      setStatus({ type: 'success', text: `Payment recorded! ${form.client_name} — ₹${form.amount_received.toLocaleString('en-IN')}` })
      setForm((f) => ({ ...f, client_name: '', invoice_no: '', amount_received: 0, transaction_no: '', remarks: '' }))
      refreshLists()
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-2xl">
      {pending.length > 0 && (
        <div className="mb-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500">Current Pending Clients</p>
          <div className="space-y-1">
            {pending.map((p) => (
              <p key={p.client} className="rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-700">
                ⚠️ <b>{p.client}</b> — ₹{p.amount.toLocaleString('en-IN')}
              </p>
            ))}
          </div>
        </div>
      )}
      <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-4">
        <Field label="Payment Date">
          <input type="date" className={inputClass} value={form.payment_date} onChange={(e) => setForm({ ...form, payment_date: e.target.value })} />
        </Field>
        <Field label="Client *">
          <select className={inputClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })}>
            <option value="">-- Select Client --</option>
            {clientOptions.map((c) => <option key={c}>{c}</option>)}
          </select>
        </Field>
        <Field label="Invoice No">
          <input className={inputClass} value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
        </Field>
        <Field label="Amount Received *">
          <input type="number" step="1000" className={inputClass} value={form.amount_received} onChange={(e) => setForm({ ...form, amount_received: Number(e.target.value) })} />
        </Field>
        <Field label="Payment Mode">
          <select className={inputClass} value={form.payment_mode} onChange={(e) => setForm({ ...form, payment_mode: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.payment_mode_options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </Field>
        <Field label="Transaction No">
          <input className={inputClass} value={form.transaction_no} onChange={(e) => setForm({ ...form, transaction_no: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <Field label="Remarks">
            <input className={inputClass} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
          </Field>
        </div>
        <div className="col-span-2">
          <button type="submit" disabled={saving} className="w-full rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
            {saving ? 'Saving…' : 'Record Payment'}
          </button>
          <StatusMessage status={status} />
        </div>
      </form>
    </div>
  )
}

interface EntriesData {
  sales?: Record<string, unknown>[]
  billing?: Record<string, unknown>[]
  tender?: Record<string, unknown>[]
  stock?: { rows: Record<string, unknown>[]; total_in: number; total_out: number }
}

function EntryTable({ title, rows }: { title: string; rows: Record<string, unknown>[] }) {
  if (!rows || rows.length === 0) {
    return (
      <div className="mb-6">
        <h4 className="mb-2 text-sm font-semibold text-neutral-700">{title}</h4>
        <p className="text-sm text-neutral-500">No new entries yet</p>
      </div>
    )
  }
  const columns = Object.keys(rows[0])
  return (
    <div className="mb-6">
      <h4 className="mb-2 text-sm font-semibold text-neutral-700">
        {title} <span className="font-normal text-neutral-400">({rows.length})</span>
      </h4>
      <div className="overflow-x-auto rounded-lg border border-neutral-200 shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-neutral-50 text-left text-xs uppercase tracking-wide text-neutral-500">
            <tr>
              {columns.map((c) => (
                <th key={c} className="whitespace-nowrap px-3 py-2">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i} className="border-t border-neutral-100 hover:bg-neutral-50">
                {columns.map((c) => (
                  <td key={c} className="tabular-nums whitespace-nowrap px-3 py-2 text-neutral-700">
                    {String(row[c] ?? '')}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function ViewEntriesTab({ show }: { show: string[] }) {
  const [data, setData] = useState<EntriesData | null>(null)
  const [loading, setLoading] = useState(true)
  const showKey = show.join(',')

  useEffect(() => {
    setLoading(true)
    apiGet<EntriesData>(`/api/data-entry/entries?show=${showKey}`)
      .then(setData)
      .finally(() => setLoading(false))
  }, [showKey])

  if (loading) return <p className="text-sm text-neutral-500">Loading…</p>
  if (!data) return null

  return (
    <div>
      {show.includes('sales') && <EntryTable title="📦 Sales Entries" rows={data.sales ?? []} />}
      {show.includes('billing') && <EntryTable title="💳 Billing Entries" rows={data.billing ?? []} />}
      {show.includes('tender') && <EntryTable title="📝 Tender Entries" rows={data.tender ?? []} />}
      {show.includes('stock') && data.stock && (
        <div>
          <div className="mb-3 flex gap-3">
            <div className="rounded-lg border border-neutral-200 bg-white px-4 py-2 text-sm shadow-sm">
              Total In: <b className="tabular-nums text-neutral-900">{data.stock.total_in}</b> units
            </div>
            <div className="rounded-lg border border-neutral-200 bg-white px-4 py-2 text-sm shadow-sm">
              Total Out: <b className="tabular-nums text-neutral-900">{data.stock.total_out}</b> units
            </div>
          </div>
          <EntryTable title="📦 Stock Entries" rows={data.stock.rows} />
        </div>
      )}
    </div>
  )
}

interface TabDef {
  value: string
  label: string
  content: React.ReactNode
}

// Mirrors login_dashboard.py's show_data_entry() per-role tab sets exactly —
// each desk only sees the entry forms relevant to its own work.
function tabsForRole(role: string | undefined, meta: DataEntryMeta): TabDef[] {
  switch (role) {
    case 'desk1':
      return [
        { value: 'sales', label: 'Sales Entry', content: <SalesEntryForm meta={meta} /> },
        { value: 'view', label: 'View Entries', content: <ViewEntriesTab show={['sales']} /> },
      ]
    case 'desk2':
      return [
        { value: 'tender', label: 'Tender Entry', content: <TenderEntryForm meta={meta} /> },
        { value: 'submission', label: 'Submission Log', content: <TenderSubmissionForm meta={meta} /> },
        { value: 'view', label: 'View Entries', content: <ViewEntriesTab show={['tender']} /> },
      ]
    case 'desk3':
      return [
        { value: 'billing', label: 'Billing Entry', content: <BillingEntryForm meta={meta} /> },
        { value: 'outstanding', label: 'Outstanding Update', content: <OutstandingUpdateForm meta={meta} /> },
        { value: 'view', label: 'View Entries', content: <ViewEntriesTab show={['billing']} /> },
      ]
    case 'desk4':
      return [
        { value: 'stock-in', label: 'Stock In', content: <StockInForm meta={meta} /> },
        { value: 'stock-dispatch', label: 'Stock Dispatch', content: <StockDispatchForm meta={meta} /> },
        { value: 'view', label: 'View Entries', content: <ViewEntriesTab show={['stock']} /> },
      ]
    default: // md — every entry type
      return [
        { value: 'sales', label: 'Sales', content: <SalesEntryForm meta={meta} /> },
        { value: 'billing', label: 'Billing', content: <BillingEntryForm meta={meta} /> },
        { value: 'tender', label: 'Tender', content: <TenderEntryForm meta={meta} /> },
        { value: 'submission', label: 'Submission', content: <TenderSubmissionForm meta={meta} /> },
        { value: 'stock-in', label: 'Stock In', content: <StockInForm meta={meta} /> },
        { value: 'stock-dispatch', label: 'Stock Out', content: <StockDispatchForm meta={meta} /> },
        { value: 'outstanding', label: 'Outstanding', content: <OutstandingUpdateForm meta={meta} /> },
        {
          value: 'view',
          label: 'View All',
          content: <ViewEntriesTab show={['sales', 'billing', 'tender', 'stock']} />,
        },
      ]
  }
}

export function DataEntry() {
  const role = useAuthStore((s) => s.user?.role)
  const { meta, loading } = useDataEntryMeta()

  if (loading) {
    return (
      <div>
        <TopBar title="Data Entry" subtitle="Add new sales, billing, tender, and stock records" />
        <p className="text-sm text-neutral-500">Loading…</p>
      </div>
    )
  }

  const tabs = tabsForRole(role, meta)

  return (
    <div>
      <TopBar title="Data Entry" subtitle="Add new sales, billing, tender, and stock records" />
      <Tabs defaultValue={tabs[0].value}>
        <TabsList>
          {tabs.map((t) => (
            <TabsTrigger key={t.value} value={t.value}>
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabs.map((t) => (
          <TabsContent key={t.value} value={t.value}>
            {t.content}
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}
