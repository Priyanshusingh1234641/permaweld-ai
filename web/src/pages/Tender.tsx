import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MetricCard } from '../components/MetricCard'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet, apiPost } from '../lib/apiClient'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'

interface TenderOverview {
  total_tenders: number
  total_value: number
  po_received: number
  top_client: string
  win_rate: number
  po_status_breakdown: { status: string; count: number }[]
  top_clients: { client: string; value: number }[]
  top_products: { product: string; value: number }[]
}

const PIE_COLORS = ['#B45309', '#D97706', '#FBBF24', '#E65100', '#6A1B9A', '#C62828']

function formatRupees(value: number): string {
  return `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className={labelClass}>{label}</label>
      {children}
    </div>
  )
}

// The "New Tender / Saved Tenders / Awarded" tabs below mirror
// login_dashboard.py's show_tender() tabs of the same name — a quotation-style
// tracker backed by modules_data.py's tenders.json/awarded.json, separate from
// the Excel-based tender_data.xlsx that the Overview/Data tabs above read.
interface TenderRecord {
  offer_no: string
  date: string
  category: string
  client_name: string
  address: string
  state: string
  tender_value: number
  status: string
  validity: string
  remarks: string
  product_type?: string
  quantity?: string
  unit?: string
  service_type?: string
  audit_type?: string
  no_audits?: string
}

function emptyTender(offerNo: string): TenderRecord {
  return {
    offer_no: offerNo,
    date: new Date().toISOString().slice(0, 10),
    category: 'Product',
    client_name: '',
    address: '',
    state: 'Karnataka',
    tender_value: 0,
    status: 'Pending',
    validity: '30',
    remarks: '',
    product_type: '',
    quantity: '',
    unit: 'KG',
    service_type: '',
    audit_type: '',
    no_audits: '',
  }
}

function NewTenderTab({ refreshKey, onSaved }: { refreshKey: number; onSaved: () => void }) {
  const [states, setStates] = useState<string[]>(['Karnataka'])
  const [savedList, setSavedList] = useState<TenderRecord[]>([])
  const [selected, setSelected] = useState('New')
  const [form, setForm] = useState<TenderRecord>(emptyTender(''))
  const [products, setProducts] = useState<string[]>([])
  const [productStock, setProductStock] = useState<{ unit?: string; price_per_unit?: number; current_stock?: number } | null>(null)
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    apiGet<{ states: string[]; next_offer_no: string }>('/api/tender/meta').then((r) => {
      setStates(r.states)
      setForm((f) => ({ ...f, offer_no: r.next_offer_no }))
    })
    apiGet<{ products: string[] }>('/api/stock/products').then((r) => setProducts(r.products))
  }, [])

  useEffect(() => {
    apiGet<{ rows: TenderRecord[] }>('/api/tender/saved').then((r) => setSavedList(r.rows))
  }, [refreshKey])

  useEffect(() => {
    if (selected === 'New') return
    const existing = savedList.find((t) => t.offer_no === selected)
    if (existing) setForm({ ...emptyTender(selected), ...existing })
  }, [selected, savedList])

  useEffect(() => {
    if (form.category === 'Product' && form.product_type) {
      apiGet<{ unit?: string; price_per_unit?: number; current_stock?: number }>(
        `/api/stock/products/${encodeURIComponent(form.product_type)}`
      )
        .then(setProductStock)
        .catch(() => setProductStock(null))
    }
  }, [form.product_type, form.category])

  const qtyNum = Number(form.quantity) || 0
  const price = productStock?.price_per_unit ?? 0
  const productGross = qtyNum * price

  const noAuditsNum = Number(form.no_audits) || 1
  const subtotal = form.category === 'Service' ? form.tender_value * noAuditsNum : form.tender_value
  const isKarnataka = form.state.trim().toLowerCase() === 'karnataka'
  const gstAmount = subtotal * 0.18
  const grandTotal = subtotal + gstAmount
  const gstType = isKarnataka ? 'CGST+SGST' : 'IGST'

  async function handleSave() {
    if (!form.client_name || form.tender_value <= 0) {
      setStatus({ type: 'error', text: 'Client name and tender value are required' })
      return
    }
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/tender/saved', { ...form, subtotal, gst_type: gstType, gst_amount: gstAmount, grand_total: grandTotal })
      setStatus({ type: 'success', text: `Saved: ${form.offer_no}` })
      onSaved()
      const meta = await apiGet<{ next_offer_no: string }>('/api/tender/meta')
      setSelected('New')
      setForm(emptyTender(meta.next_offer_no))
    } catch {
      setStatus({ type: 'error', text: 'Save failed — check the fields and try again.' })
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (selected === 'New') return
    if (!confirm(`Delete ${selected}?`)) return
    await apiFetch(`/api/tender/saved/${encodeURIComponent(selected)}`, { method: 'DELETE' })
    onSaved()
    setSelected('New')
  }

  return (
    <div className="max-w-3xl">
      <Field label="Select or New">
        <select className={inputClass} value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="New">New</option>
          {savedList.map((t) => (
            <option key={t.offer_no} value={t.offer_no}>
              {t.offer_no}
            </option>
          ))}
        </select>
      </Field>

      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="Offer No">
          <input className={inputClass} value={form.offer_no} onChange={(e) => setForm({ ...form, offer_no: e.target.value })} />
        </Field>
        <Field label="Category">
          <select className={inputClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Date">
          <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Client Name *">
          <input className={inputClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
        </Field>
        <Field label="Address">
          <input className={inputClass} value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="State">
          <select className={inputClass} value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })}>
            {states.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="Value (Rs) *">
          <input
            type="number"
            step="1000"
            className={inputClass}
            value={form.tender_value}
            onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })}
          />
        </Field>
        <Field label="Status">
          <select className={inputClass} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
            <option>Pending</option>
            <option>Won</option>
            <option>Lost</option>
            <option>Cancelled</option>
          </select>
        </Field>
      </div>

      {form.category === 'Product' ? (
        <div className="mt-4">
          <h4 className="mb-2 text-sm font-semibold text-neutral-700">Product Details</h4>
          <div className="grid grid-cols-3 gap-4">
            <Field label="Product">
              <input
                list="tender-products"
                className={inputClass}
                value={form.product_type}
                onChange={(e) => setForm({ ...form, product_type: e.target.value })}
              />
              <datalist id="tender-products">
                {products.map((p) => (
                  <option key={p} value={p} />
                ))}
              </datalist>
            </Field>
            <Field label="Quantity">
              <input className={inputClass} value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
            </Field>
            <Field label="Unit">
              <input
                className={inputClass}
                value={productStock?.unit ?? form.unit}
                onChange={(e) => setForm({ ...form, unit: e.target.value })}
              />
            </Field>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <MetricCard label="Stock Available" value={`${productStock?.current_stock ?? 0} ${productStock?.unit ?? ''}`} variant="blue" />
            <MetricCard label="Gross (Qty × Price)" value={formatRupees(productGross)} variant="green" />
          </div>
        </div>
      ) : (
        <div className="mt-4">
          <h4 className="mb-2 text-sm font-semibold text-neutral-700">Service Details</h4>
          <div className="grid grid-cols-3 gap-4">
            <Field label="Service Type">
              <input className={inputClass} value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
            </Field>
            <Field label="Audit Type">
              <input className={inputClass} value={form.audit_type} onChange={(e) => setForm({ ...form, audit_type: e.target.value })} />
            </Field>
            <Field label="No. Audits">
              <input className={inputClass} value={form.no_audits} onChange={(e) => setForm({ ...form, no_audits: e.target.value })} />
            </Field>
          </div>
        </div>
      )}

      <div className="mt-4 grid max-w-md grid-cols-2 gap-2 rounded-lg border border-neutral-200 bg-neutral-50 p-4 text-sm">
        <span className="text-neutral-500">Subtotal</span>
        <span className="text-right font-medium">{formatRupees(subtotal)}</span>
        <span className="text-neutral-500">GST ({gstType}, 18%)</span>
        <span className="text-right font-medium">{formatRupees(gstAmount)}</span>
        <span className="font-semibold text-neutral-700">Grand Total</span>
        <span className="text-right font-semibold text-brand-primary">{formatRupees(grandTotal)}</span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Validity (days)">
          <input className={inputClass} value={form.validity} onChange={(e) => setForm({ ...form, validity: e.target.value })} />
        </Field>
        <Field label="Remarks">
          <input className={inputClass} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
      </div>

      <div className="mt-6 flex gap-3">
        <button
          onClick={handleSave}
          disabled={saving}
          className="flex-1 rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          {saving ? 'Saving…' : 'Save Tender'}
        </button>
        {selected !== 'New' && (
          <button onClick={handleDelete} className="rounded-lg border border-red-200 px-4 py-2.5 text-sm text-red-600 hover:bg-red-50">
            Delete {selected}
          </button>
        )}
      </div>
      {status && <p className={`mt-3 text-sm ${status.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{status.text}</p>}
    </div>
  )
}

function SavedTendersTab({ refreshKey }: { refreshKey: number }) {
  const [rows, setRows] = useState<TenderRecord[]>([])
  const [search, setSearch] = useState('')

  useEffect(() => {
    apiGet<{ rows: TenderRecord[] }>('/api/tender/saved').then((r) => setRows(r.rows))
  }, [refreshKey])

  const filtered = rows.filter((r) => (search ? JSON.stringify(r).toLowerCase().includes(search.toLowerCase()) : true))
  const totalValue = rows.reduce((s, r) => s + (Number(r.tender_value) || 0), 0)

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <MetricCard label="Total Tenders" value={`${rows.length}`} variant="green" />
        <MetricCard label="Total Value" value={formatRupees(totalValue)} variant="blue" />
        <MetricCard label="Won" value={`${rows.filter((r) => r.status === 'Won').length}`} variant="orange" />
      </div>
      <input
        className="mb-3 w-full max-w-sm rounded-lg border border-neutral-200 px-3 py-1.5 text-sm"
        placeholder="Search saved tenders…"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      {filtered.length === 0 ? (
        <p className="text-sm text-neutral-400">No saved tenders yet.</p>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-neutral-200">
          <table className="w-full text-left text-xs">
            <thead className="bg-brand-tint">
              <tr>
                <th className="px-3 py-2 font-medium text-neutral-600">Offer No</th>
                <th className="px-3 py-2 font-medium text-neutral-600">Client</th>
                <th className="px-3 py-2 font-medium text-neutral-600">Category</th>
                <th className="px-3 py-2 font-medium text-neutral-600">Value</th>
                <th className="px-3 py-2 font-medium text-neutral-600">Status</th>
                <th className="px-3 py-2 font-medium text-neutral-600">Date</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((t) => (
                <tr key={t.offer_no} className="border-t border-neutral-100">
                  <td className="px-3 py-1.5 text-neutral-700">{t.offer_no}</td>
                  <td className="px-3 py-1.5 text-neutral-700">{t.client_name}</td>
                  <td className="px-3 py-1.5 text-neutral-700">{t.category}</td>
                  <td className="px-3 py-1.5 text-neutral-700">{formatRupees(Number(t.tender_value) || 0)}</td>
                  <td className="px-3 py-1.5 text-neutral-700">{t.status}</td>
                  <td className="px-3 py-1.5 text-neutral-700">{t.date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

interface AwardedRecord {
  offer_no: string
  category: string
  client_name: string
  address: string
  awarded_value: number
  po_no: string
  po_date: string
  service_type: string
  type_of_audit: string
  no_of_audits: string
  po_validity: string
  frequency: string
  scope: string
  location: string
  remarks: string
}

const emptyAwarded: AwardedRecord = {
  offer_no: '',
  category: 'Product',
  client_name: '',
  address: '',
  awarded_value: 0,
  po_no: '',
  po_date: new Date().toISOString().slice(0, 10),
  service_type: '',
  type_of_audit: '',
  no_of_audits: '',
  po_validity: '12',
  frequency: 'Monthly',
  scope: '',
  location: '',
  remarks: '',
}

function AwardedListTab({ refreshKey }: { refreshKey: number }) {
  const [rows, setRows] = useState<AwardedRecord[]>([])

  useEffect(() => {
    apiGet<{ rows: AwardedRecord[] }>('/api/tender/awarded').then((r) => setRows(r.rows))
  }, [refreshKey])

  if (rows.length === 0) return <p className="text-sm text-neutral-500">No awarded orders yet. Add from "Add Awarded" tab.</p>

  const totalValue = rows.reduce((s, r) => s + (Number(r.awarded_value) || 0), 0)
  const productCount = rows.filter((r) => r.category === 'Product').length

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <MetricCard label="Total Awarded" value={`${rows.length}`} variant="green" />
        <MetricCard label="Total Value" value={formatRupees(totalValue)} variant="blue" />
        <MetricCard label="Products" value={`${productCount}`} variant="orange" />
      </div>
      <div className="overflow-x-auto rounded-xl border border-neutral-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-brand-tint">
            <tr>
              <th className="px-3 py-2 font-medium text-neutral-600">Offer No</th>
              <th className="px-3 py-2 font-medium text-neutral-600">Client</th>
              <th className="px-3 py-2 font-medium text-neutral-600">PO No</th>
              <th className="px-3 py-2 font-medium text-neutral-600">Value</th>
              <th className="px-3 py-2 font-medium text-neutral-600">PO Date</th>
              <th className="px-3 py-2 font-medium text-neutral-600">Frequency</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((a, i) => (
              <tr key={i} className="border-t border-neutral-100">
                <td className="px-3 py-1.5 text-neutral-700">{a.offer_no}</td>
                <td className="px-3 py-1.5 text-neutral-700">{a.client_name}</td>
                <td className="px-3 py-1.5 text-neutral-700">{a.po_no}</td>
                <td className="px-3 py-1.5 text-neutral-700">{formatRupees(Number(a.awarded_value) || 0)}</td>
                <td className="px-3 py-1.5 text-neutral-700">{a.po_date}</td>
                <td className="px-3 py-1.5 text-neutral-700">{a.frequency}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function AddAwardedTab({ onSaved }: { onSaved: () => void }) {
  const [tenders, setTenders] = useState<TenderRecord[]>([])
  const [selected, setSelected] = useState('')
  const [form, setForm] = useState<AwardedRecord>(emptyAwarded)
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    apiGet<{ rows: TenderRecord[] }>('/api/tender/saved').then((r) => setTenders(r.rows))
  }, [])

  useEffect(() => {
    const t = tenders.find((x) => x.offer_no === selected)
    if (t) {
      setForm((f) => ({
        ...f,
        offer_no: t.offer_no,
        category: t.category,
        client_name: t.client_name,
        address: t.address,
        awarded_value: t.tender_value,
        service_type: t.service_type ?? '',
        type_of_audit: t.audit_type ?? '',
        no_of_audits: t.no_audits ?? '',
        po_validity: t.validity ?? '12',
      }))
    }
  }, [selected, tenders])

  async function handleSave() {
    if (!selected) {
      setStatus({ type: 'error', text: 'Select a tender offer no first' })
      return
    }
    setSaving(true)
    setStatus(null)
    try {
      await apiPost('/api/tender/awarded', form)
      setStatus({ type: 'success', text: 'Awarded order saved!' })
      onSaved()
      setSelected('')
      setForm(emptyAwarded)
    } catch {
      setStatus({ type: 'error', text: 'Save failed — try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-3xl">
      <Field label="Select Offer No">
        <select className={inputClass} value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">-- Select --</option>
          {tenders.map((t) => (
            <option key={t.offer_no} value={t.offer_no}>
              {t.offer_no} — {t.client_name}
            </option>
          ))}
        </select>
      </Field>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Category">
          <select className={inputClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Offer No">
          <input className={inputClass} value={form.offer_no} onChange={(e) => setForm({ ...form, offer_no: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Field label="Client Name">
          <input className={inputClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
        </Field>
        <Field label="Address">
          <input className={inputClass} value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="Awarded Value (Rs)">
          <input
            type="number"
            step="1000"
            className={inputClass}
            value={form.awarded_value}
            onChange={(e) => setForm({ ...form, awarded_value: Number(e.target.value) })}
          />
        </Field>
        <Field label="PO Number">
          <input className={inputClass} value={form.po_no} onChange={(e) => setForm({ ...form, po_no: e.target.value })} />
        </Field>
        <Field label="PO Date">
          <input type="date" className={inputClass} value={form.po_date} onChange={(e) => setForm({ ...form, po_date: e.target.value })} />
        </Field>
      </div>

      <h4 className="mb-2 mt-4 text-sm font-semibold text-neutral-700">Service / Audit Details</h4>
      <div className="grid grid-cols-3 gap-4">
        <Field label="Type of Service/Audit">
          <input className={inputClass} value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
        </Field>
        <Field label="Type of Audit">
          <input className={inputClass} value={form.type_of_audit} onChange={(e) => setForm({ ...form, type_of_audit: e.target.value })} />
        </Field>
        <Field label="No. of Audits">
          <input className={inputClass} value={form.no_of_audits} onChange={(e) => setForm({ ...form, no_of_audits: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-4">
        <Field label="PO Validity (months)">
          <input className={inputClass} value={form.po_validity} onChange={(e) => setForm({ ...form, po_validity: e.target.value })} />
        </Field>
        <Field label="Frequency">
          <input className={inputClass} value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })} />
        </Field>
        <Field label="Scope of Work">
          <input className={inputClass} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4">
        <Field label="Location">
          <input className={inputClass} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4">
        <Field label="Remarks">
          <input className={inputClass} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
      </div>

      <button
        onClick={handleSave}
        disabled={saving}
        className="mt-6 w-full max-w-md rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50"
      >
        {saving ? 'Saving…' : 'Save Awarded Order'}
      </button>
      {status && <p className={`mt-3 text-sm ${status.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{status.text}</p>}
    </div>
  )
}

function AwardedTab({ refreshKey, bump }: { refreshKey: number; bump: () => void }) {
  return (
    <Tabs defaultValue="list">
      <TabsList>
        <TabsTrigger value="list">Awarded List</TabsTrigger>
        <TabsTrigger value="add">Add Awarded</TabsTrigger>
      </TabsList>
      <TabsContent value="list">
        <AwardedListTab refreshKey={refreshKey} />
      </TabsContent>
      <TabsContent value="add">
        <AddAwardedTab onSaved={bump} />
      </TabsContent>
    </Tabs>
  )
}

export function Tender() {
  const [overview, setOverview] = useState<TenderOverview | null>(null)
  const [rows, setRows] = useState<Record<string, unknown>[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      apiGet<TenderOverview>('/api/tender/overview'),
      apiGet<{ rows: Record<string, unknown>[] }>('/api/tender/data'),
    ])
      .then(([ov, data]) => {
        setOverview(ov)
        setRows(data.rows)
      })
      .finally(() => setLoading(false))
  }, [])

  const filteredRows = rows.filter((r) =>
    search ? JSON.stringify(r).toLowerCase().includes(search.toLowerCase()) : true
  )
  const columns = rows.length > 0 ? Object.keys(rows[0]).slice(0, 8) : []

  const [refreshKey, setRefreshKey] = useState(0)
  const bump = () => setRefreshKey((k) => k + 1)

  return (
    <div>
      <TopBar title="Tender" subtitle="Tender pipeline, PO status, and value breakdown" />

      {loading || !overview ? (
        <p className="text-sm text-neutral-500">Loading…</p>
      ) : (
        <Tabs defaultValue="overview">
          <TabsList>
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="data">Data</TabsTrigger>
            <TabsTrigger value="new">New Tender</TabsTrigger>
            <TabsTrigger value="saved">Saved Tenders</TabsTrigger>
            <TabsTrigger value="awarded">Awarded</TabsTrigger>
          </TabsList>

          <TabsContent value="overview">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard label="Total Tenders" value={overview.total_tenders.toLocaleString('en-IN')} variant="green" />
              <MetricCard label="Total Value" value={formatRupees(overview.total_value)} variant="blue" />
              <MetricCard label="PO Received" value={overview.po_received.toLocaleString('en-IN')} variant="orange" />
              <MetricCard label="Win Rate" value={`${overview.win_rate}%`} variant={overview.win_rate > 30 ? 'green' : 'red'} />
            </div>

            <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-2xl border border-neutral-200 bg-white p-5">
                <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">PO Status Breakdown</h3>
                <ResponsiveContainer width="100%" height={260}>
                  <PieChart>
                    <Pie data={overview.po_status_breakdown} dataKey="count" nameKey="status" innerRadius={50} outerRadius={90}>
                      {overview.po_status_breakdown.map((_, i) => (
                        <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <div className="rounded-2xl border border-neutral-200 bg-white p-5">
                <h3 className="font-display mb-4 text-sm font-semibold text-neutral-700">Top Clients by Value</h3>
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={overview.top_clients} layout="vertical" margin={{ left: 60 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#fef3c7" />
                    <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                    <YAxis type="category" dataKey="client" tick={{ fontSize: 10 }} width={100} />
                    <Tooltip formatter={(v) => formatRupees(Number(v ?? 0))} />
                    <Bar dataKey="value" fill="#1565C0" radius={[0, 6, 6, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </TabsContent>

          <TabsContent value="data">
            <input
              className="mb-3 w-full max-w-sm rounded-lg border border-neutral-200 px-3 py-1.5 text-sm"
              placeholder="Search tenders…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <div className="overflow-x-auto rounded-xl border border-neutral-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-brand-tint">
                  <tr>
                    {columns.map((c) => (
                      <th key={c} className="px-3 py-2 font-medium text-neutral-600">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.slice(0, 100).map((row, i) => (
                    <tr key={i} className="border-t border-neutral-100">
                      {columns.map((c) => (
                        <td key={c} className="px-3 py-1.5 text-neutral-700">
                          {String(row[c] ?? '')}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-neutral-400">
              Showing {Math.min(filteredRows.length, 100)} of {filteredRows.length} rows
            </p>
          </TabsContent>

          <TabsContent value="new">
            <NewTenderTab refreshKey={refreshKey} onSaved={bump} />
          </TabsContent>

          <TabsContent value="saved">
            <SavedTendersTab refreshKey={refreshKey} />
          </TabsContent>

          <TabsContent value="awarded">
            <AwardedTab refreshKey={refreshKey} bump={bump} />
          </TabsContent>
        </Tabs>
      )}
    </div>
  )
}
