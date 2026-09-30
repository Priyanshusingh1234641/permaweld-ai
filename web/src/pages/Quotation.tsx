import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ClientCombobox } from '../components/ClientCombobox'
import { GstBreakdown } from '../components/GstBreakdown'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet } from '../lib/apiClient'
import { useDataEntryMeta } from '../lib/useDataEntryMeta'
import { useAuthStore } from '../store/authStore'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'

const UOM_OPTIONS = ['KG', 'LITRE', 'NOS', 'SET', 'PACK', 'MTR']

// Mirrors login_dashboard.py's show_quotation() HSN_CODES_MAP — auto-fills
// HSN/SAC when a known product name is picked from the dropdown.
const HSN_CODES_MAP: Record<string, string> = {
  'OMEGA 51': '34031900', 'OMEGA 77': '34031900', 'OMEGA 85': '3403',
  'OMEGA 65': '3403', 'OMEGA 73': '3403', 'OMEGA 71': '3403',
  MAGNA: '3403', TLV: '84818090', CTRL: '3403', VELPLEX: '34031900',
}
function autoHsn(product: string): string {
  const upper = (product || '').toUpperCase()
  if (HSN_CODES_MAP[upper]) return HSN_CODES_MAP[upper]
  for (const [k, v] of Object.entries(HSN_CODES_MAP)) {
    if (upper.startsWith(k)) return v
  }
  return '34031900'
}

interface Item {
  sn_no: string
  product: string
  description: string
  qty: number
  uom: string
  hsn: string
  rate: number
}

const emptyItem: Item = { sn_no: '', product: '', description: '', qty: 1, uom: 'NOS', hsn: '', rate: 0 }

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}

interface EditQuote {
  quote_no: string
  category?: string
  client_name?: string
  client?: string
  client_addr?: string
  client_city?: string
  client_state?: string
  client_pin?: string
  client_gstin?: string
  client_state_code?: string
  items?: Item[]
  terms?: string[]
  scope?: string
}

function NewQuotationTab({ defaultCategory, editQuote }: { defaultCategory: 'Product' | 'Service'; editQuote: EditQuote | null }) {
  const { meta } = useDataEntryMeta()
  const [productList, setProductList] = useState<string[]>([])

  const [quoteNo, setQuoteNo] = useState('')
  const [category, setCategory] = useState<'Product' | 'Service'>(defaultCategory)
  const [client, setClient] = useState({ name: '', address: '', city: '', state: 'Karnataka', pincode: '', gstin: '', state_code: '' })
  const [items, setItems] = useState<Item[]>([{ ...emptyItem }])
  const [svc, setSvc] = useState({ type: '', qty: 1, rate: 0 })
  const [addPf, setAddPf] = useState(false)
  const [terms, setTerms] = useState('')
  const [scope, setScope] = useState('')
  const [saving, setSaving] = useState(false)
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  useEffect(() => {
    apiGet<{ quote_no: string; defaults: { terms: string[] } }>('/api/quotation/next-number').then((r) => {
      setQuoteNo(r.quote_no)
      setTerms(r.defaults.terms.join('\n'))
    })
    apiGet<{ products: string[] }>('/api/stock/products').then((r) => setProductList(r.products)).catch(() => {})
  }, [])

  // Pre-fill from a "Edit" click on Past Quotations
  useEffect(() => {
    if (!editQuote) return
    setClient({
      name: editQuote.client_name ?? editQuote.client ?? '',
      address: editQuote.client_addr ?? '',
      city: editQuote.client_city ?? '',
      state: editQuote.client_state ?? 'Karnataka',
      pincode: editQuote.client_pin ?? '',
      gstin: editQuote.client_gstin ?? '',
      state_code: editQuote.client_state_code ?? '',
    })
    if (editQuote.items && editQuote.items.length > 0) setItems(editQuote.items)
    if (editQuote.terms) setTerms(editQuote.terms.join('\n'))
    if (editQuote.scope) setScope(editQuote.scope)
    setCategory((editQuote.category as 'Product' | 'Service') || 'Product')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editQuote])

  const isIgst = client.state.trim().toLowerCase() !== 'karnataka'
  const subtotal = category === 'Service' ? svc.qty * svc.rate : items.reduce((s, i) => s + i.qty * i.rate, 0)
  const pfAmt = category === 'Product' && addPf ? subtotal * 0.02 : 0
  const subFinal = subtotal + pfAmt

  function updateItem(idx: number, patch: Partial<Item>) {
    setItems((its) => its.map((it, i) => (i === idx ? { ...it, ...patch } : it)))
  }

  function handleProductPick(idx: number, product: string) {
    updateItem(idx, { product, hsn: autoHsn(product) })
  }

  async function handleGenerate() {
    if (!client.name) return setStatus({ type: 'error', text: 'Client name is required' })
    if (subtotal <= 0) return setStatus({ type: 'error', text: category === 'Service' ? 'Enter service quantity and rate' : 'Add at least one item with price' })

    const outItems: Item[] =
      category === 'Service'
        ? [{ sn_no: '', product: svc.type, description: svc.type, qty: svc.qty, uom: 'Service', hsn: '9987', rate: svc.rate }]
        : items

    setSaving(true)
    setStatus(null)
    try {
      const res = await apiFetch('/api/quotation/generate', {
        method: 'POST',
        body: JSON.stringify({
          category,
          client,
          items: outItems,
          add_pf: addPf,
          terms: terms.split('\n').filter((t) => t.trim()),
          scope,
        }),
      })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Generation failed')
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Quotation_${quoteNo.replace(/\//g, '_')}.pdf`
      a.click()
      URL.revokeObjectURL(url)
      setStatus({ type: 'success', text: `Quotation ${quoteNo} generated and downloaded!` })
      setClient({ name: '', address: '', city: '', state: 'Karnataka', pincode: '', gstin: '', state_code: '' })
      setItems([{ ...emptyItem }])
      setSvc({ type: '', qty: 1, rate: 0 })
      apiGet<{ quote_no: string }>('/api/quotation/next-number').then((r) => setQuoteNo(r.quote_no))
    } catch (e: any) {
      setStatus({ type: 'error', text: e.message || 'Generation failed' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="mb-4 flex items-center gap-4">
        <div className="rounded-lg border border-brand-primary/20 bg-brand-tint px-4 py-2 text-sm text-green-800">
          Quotation No: <b>{quoteNo}</b>
        </div>
        <div>
          <label className={labelClass}>Category</label>
          <select className={inputClass} value={category} onChange={(e) => setCategory(e.target.value as 'Product' | 'Service')}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </div>
      </div>

      <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">Customer Details</h3>
      <div className="grid max-w-3xl grid-cols-2 gap-4">
        <div className="col-span-2">
          <label className={labelClass}>Company Name *</label>
          <ClientCombobox id="quote-clients" className={inputClass} clients={meta.clients} value={client.name} onChange={(v) => setClient({ ...client, name: v })} />
        </div>
        <div className="col-span-2">
          <label className={labelClass}>Address</label>
          <input className={inputClass} value={client.address} onChange={(e) => setClient({ ...client, address: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>City</label>
          <input className={inputClass} value={client.city} onChange={(e) => setClient({ ...client, city: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>State *</label>
          <select className={inputClass} value={client.state} onChange={(e) => setClient({ ...client, state: e.target.value })}>
            {meta.states.map((s) => <option key={s}>{s}</option>)}
          </select>
        </div>
        <div>
          <label className={labelClass}>Pincode</label>
          <input className={inputClass} value={client.pincode} onChange={(e) => setClient({ ...client, pincode: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>Customer GSTIN</label>
          <input className={inputClass} value={client.gstin} onChange={(e) => setClient({ ...client, gstin: e.target.value })} />
        </div>
        <div>
          <label className={labelClass}>State Code</label>
          <input className={inputClass} value={client.state_code} onChange={(e) => setClient({ ...client, state_code: e.target.value })} />
        </div>
      </div>

      <p className={`mt-3 max-w-3xl rounded-lg px-3 py-1.5 text-xs ${isIgst ? 'bg-amber-50 text-amber-700' : 'bg-green-50 text-green-700'}`}>
        {isIgst ? '🌐 Outside Karnataka → IGST @18%' : '📍 Karnataka → CGST 9% + SGST 9%'}
      </p>

      {category === 'Service' ? (
        <>
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-neutral-700">Service Details</h3>
          <div className="grid max-w-3xl grid-cols-3 gap-4">
            <div>
              <label className={labelClass}>Service Type</label>
              <input className={inputClass} placeholder="Energy Audit / AMC" value={svc.type} onChange={(e) => setSvc({ ...svc, type: e.target.value })} />
            </div>
            <div>
              <label className={labelClass}>Quantity</label>
              <input type="number" className={inputClass} value={svc.qty} onChange={(e) => setSvc({ ...svc, qty: Number(e.target.value) })} />
            </div>
            <div>
              <label className={labelClass}>Rate (Rs)</label>
              <input type="number" className={inputClass} value={svc.rate} onChange={(e) => setSvc({ ...svc, rate: Number(e.target.value) })} />
            </div>
          </div>
          <p className="mt-2 text-xs text-neutral-500">Service Amount: {formatRupees(svc.qty * svc.rate)}</p>
        </>
      ) : (
        <>
          <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-neutral-700">Items</h3>
          <div className="space-y-3">
            {items.map((item, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 rounded-lg border border-neutral-200 p-3">
                <input className={`${inputClass} col-span-2`} placeholder="Part No" value={item.sn_no} onChange={(e) => updateItem(idx, { sn_no: e.target.value })} />
                {productList.length > 0 ? (
                  <select className={`${inputClass} col-span-2`} value={productList.includes(item.product) ? item.product : ''} onChange={(e) => e.target.value && handleProductPick(idx, e.target.value)}>
                    <option value="">-- Type manually --</option>
                    {productList.map((p) => <option key={p}>{p}</option>)}
                  </select>
                ) : null}
                <input
                  className={`${inputClass} col-span-2`}
                  placeholder="Product name"
                  value={item.product}
                  onChange={(e) => updateItem(idx, { product: e.target.value, hsn: item.hsn || autoHsn(e.target.value) })}
                />
                <input className={`${inputClass} col-span-2`} placeholder="Description" value={item.description} onChange={(e) => updateItem(idx, { description: e.target.value })} />
                <input type="number" className={`${inputClass} col-span-1`} placeholder="Qty" value={item.qty} onChange={(e) => updateItem(idx, { qty: Number(e.target.value) })} />
                <select className={`${inputClass} col-span-1`} value={item.uom} onChange={(e) => updateItem(idx, { uom: e.target.value })}>
                  {UOM_OPTIONS.map((u) => <option key={u}>{u}</option>)}
                </select>
                <input className={`${inputClass} col-span-1`} placeholder="HSN" value={item.hsn} onChange={(e) => updateItem(idx, { hsn: e.target.value })} />
                <input type="number" className={`${inputClass} col-span-1`} placeholder="Rate" value={item.rate} onChange={(e) => updateItem(idx, { rate: Number(e.target.value) })} />
                <div className="col-span-12 flex items-center justify-between">
                  <span className="text-xs text-neutral-500">Amount: {formatRupees(item.qty * item.rate)}</span>
                  <button
                    onClick={() => setItems((its) => its.filter((_, i) => i !== idx))}
                    className="flex items-center justify-center rounded-lg px-2 py-1 text-red-500 hover:bg-red-50"
                    type="button"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-2 flex items-center gap-4">
            <button
              type="button"
              onClick={() => setItems((its) => [...its, { ...emptyItem }])}
              className="flex items-center gap-1 rounded-lg border border-brand-primary/30 px-3 py-1.5 text-xs font-medium text-green-800 hover:bg-brand-tint"
            >
              <Plus size={14} /> Add Item
            </button>
            <label className="flex items-center gap-2 text-xs text-neutral-600">
              <input type="checkbox" checked={addPf} onChange={(e) => setAddPf(e.target.checked)} />
              Add P&F Charges (2%)
            </label>
          </div>
        </>
      )}

      <h4 className="mb-2 mt-6 text-xs font-semibold uppercase tracking-wide text-neutral-500">GST Calculation</h4>
      <GstBreakdown value={subFinal} state={client.state} gstPct={18} />

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-neutral-700">Terms &amp; Conditions</h3>
      <textarea className={inputClass} rows={6} value={terms} onChange={(e) => setTerms(e.target.value)} />

      <h3 className="font-display mb-2 mt-4 text-sm font-semibold text-neutral-700">Scope of Work / Notes</h3>
      <textarea className={inputClass} rows={3} value={scope} onChange={(e) => setScope(e.target.value)} />

      <button
        onClick={handleGenerate}
        disabled={saving}
        className="mt-6 w-full max-w-md rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50"
      >
        {saving ? 'Generating…' : 'Generate PDF Quotation'}
      </button>
      {status && <p className={`mt-3 text-sm ${status.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{status.text}</p>}
    </div>
  )
}

function PastQuotationsTab({ onEdit, role }: { onEdit: (q: EditQuote) => void; role?: string }) {
  const [quotes, setQuotes] = useState<any[]>([])
  const [search, setSearch] = useState('')

  function refresh() {
    apiGet<{ quotes: any[] }>('/api/quotation/history').then((r) => setQuotes(r.quotes))
  }

  useEffect(refresh, [])

  async function handleDownload(quoteNo: string) {
    const res = await apiFetch(`/api/quotation/download/${encodeURIComponent(quoteNo)}`)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Quotation_${quoteNo.replace(/\//g, '_')}.pdf`
    a.click()
    URL.revokeObjectURL(url)
  }

  async function handleDelete(quoteNo: string) {
    if (!confirm(`Delete quotation ${quoteNo}?`)) return
    await apiFetch(`/api/quotation/${encodeURIComponent(quoteNo)}`, { method: 'DELETE' })
    refresh()
  }

  // Category is now a free choice on every desk (no more forced Product/
  // Service per role), so "which desk should see this quote" is answered
  // purely by ownership — each desk sees only what it saved; md sees all.
  const filtered = quotes
    .filter((q) => (role === 'md' || !role ? true : q.saved_by === role))
    .filter((q) => (search ? JSON.stringify(q).toLowerCase().includes(search.toLowerCase()) : true))

  return (
    <div>
      <input
        className="mb-3 w-full max-w-sm rounded-lg border border-neutral-200 px-3 py-1.5 text-sm"
        placeholder="Search quotes…"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      <div className="space-y-2">
        {filtered.map((q) => (
          <div key={q.quote_no} className="flex items-center justify-between rounded-lg border border-neutral-200 p-3 text-sm">
            <div>
              <b>{q.quote_no}</b> — {q.client} — {formatRupees(q.grand_total)}
              <span className="ml-2 text-xs text-neutral-400">{q.date}</span>
            </div>
            <div className="flex gap-2">
              <button onClick={() => onEdit(q)} className="rounded-lg border border-neutral-200 px-3 py-1 text-xs hover:bg-neutral-50">
                Edit
              </button>
              <button onClick={() => handleDownload(q.quote_no)} className="rounded-lg border border-neutral-200 px-3 py-1 text-xs hover:bg-neutral-50">
                Download
              </button>
              <button onClick={() => handleDelete(q.quote_no)} className="rounded-lg border border-red-200 px-3 py-1 text-xs text-red-600 hover:bg-red-50">
                Delete
              </button>
            </div>
          </div>
        ))}
        {filtered.length === 0 && <p className="text-sm text-neutral-400">No quotations found.</p>}
      </div>
    </div>
  )
}

export function Quotation() {
  const role = useAuthStore((s) => s.user?.role)
  const [tab, setTab] = useState('new')
  const [editQuote, setEditQuote] = useState<EditQuote | null>(null)

  // Category is a free dropdown for every desk now — just pick a sensible
  // starting value per role (Sales Team quotes Product most often, Tender
  // Team quotes Service most often) so the field isn't blank on load.
  const defaultCategory: 'Product' | 'Service' = role === 'desk2' ? 'Service' : 'Product'

  function handleEdit(q: EditQuote) {
    setEditQuote({ ...q, quote_no: `${q.quote_no}-edit-${Date.now()}` })
    setTab('new')
  }

  return (
    <div>
      <TopBar title="Quotation Generator" subtitle="Permaweld format — professional PDF" />
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="new">New Quotation</TabsTrigger>
          <TabsTrigger value="past">Past Quotations</TabsTrigger>
        </TabsList>
        <TabsContent value="new">
          <NewQuotationTab defaultCategory={defaultCategory} editQuote={editQuote} />
        </TabsContent>
        <TabsContent value="past">
          <PastQuotationsTab onEdit={handleEdit} role={role} />
        </TabsContent>
      </Tabs>
    </div>
  )
}
