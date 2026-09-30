import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ClientCombobox } from '../components/ClientCombobox'
import { GstBreakdown } from '../components/GstBreakdown'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'
import { useDataEntryMeta } from '../lib/useDataEntryMeta'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'
const GST_RATES = [0, 5, 12, 18, 28]

interface Item {
  desc: string
  qty: number
  unit: string
  rate: number
  stock?: number
}

interface Awarded {
  offer_no: string
  client_name?: string
  po_no?: string
}

function formatRupees(value: number): string {
  return `₹${(value ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}

function NewInvoiceTab() {
  const { meta } = useDataEntryMeta()
  const [productList, setProductList] = useState<string[]>([])
  const [awarded, setAwarded] = useState<Awarded[]>([])
  const [selectedPo, setSelectedPo] = useState('None')
  const [invoiceNo, setInvoiceNo] = useState('')
  const [invoiceDate, setInvoiceDate] = useState(new Date().toISOString().slice(0, 10))
  const [clientName, setClientName] = useState('')
  const [state, setState] = useState('Karnataka')
  const [poNo, setPoNo] = useState('')
  const [items, setItems] = useState<Item[]>([{ desc: '', qty: 1, unit: 'Nos', rate: 0 }])
  const [gstApplicable, setGstApplicable] = useState(true)
  const [gstRate, setGstRate] = useState(18)
  const [status, setStatus] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    apiGet<{ invoice_no: string }>('/api/invoices/next-number').then((r) => setInvoiceNo(r.invoice_no))
    apiGet<{ rows: Awarded[] }>('/api/invoices/awarded').then((r) => setAwarded(r.rows.filter((a) => a.po_no)))
    apiGet<{ products: string[] }>('/api/stock/products').then((r) => setProductList(r.products)).catch(() => {})
  }, [])

  function handlePoSelect(value: string) {
    setSelectedPo(value)
    if (value === 'None') return
    const offerNo = value.split(' — ')[0]
    const po = awarded.find((a) => a.offer_no === offerNo)
    if (po) {
      setClientName(po.client_name ?? '')
      setPoNo(po.po_no ?? '')
    }
  }

  function updateItem(idx: number, patch: Partial<Item>) {
    setItems((its) => its.map((it, i) => (i === idx ? { ...it, ...patch } : it)))
  }

  async function handleProductPick(idx: number, product: string) {
    updateItem(idx, { desc: product })
    try {
      const detail = await apiGet<{ price_per_unit?: number; unit?: string; current_stock?: number }>(
        `/api/stock/products/${encodeURIComponent(product)}`
      )
      updateItem(idx, {
        desc: product,
        rate: detail.price_per_unit ?? 0,
        unit: detail.unit ?? 'Nos',
        stock: detail.current_stock ?? 0,
      })
    } catch {
      // product not found in stock catalog — leave manual fields as-is
    }
  }

  const subtotal = items.reduce((s, i) => s + i.qty * i.rate, 0)
  const effectiveGstPct = gstApplicable ? gstRate : 0

  async function handleSubmit() {
    if (!clientName) return setStatus({ type: 'error', text: 'Client name is required' })
    if (subtotal <= 0) return setStatus({ type: 'error', text: 'Add at least one item with price' })

    setSaving(true)
    setStatus(null)
    try {
      const res = await apiPost<{ grand_total: number }>('/api/invoices', {
        invoice_no: invoiceNo,
        invoice_date: invoiceDate,
        client_name: clientName,
        state,
        po_no: poNo,
        items: items.map(({ desc, qty, unit, rate }) => ({ desc, qty, unit, rate })),
        gst_rate: effectiveGstPct,
      })
      setStatus({ type: 'success', text: `Invoice saved! Grand Total: ${formatRupees(res.grand_total)} — stock auto-deducted.` })
      setClientName('')
      setPoNo('')
      setSelectedPo('None')
      setItems([{ desc: '', qty: 1, unit: 'Nos', rate: 0 }])
      apiGet<{ invoice_no: string }>('/api/invoices/next-number').then((r) => setInvoiceNo(r.invoice_no))
    } catch (e: any) {
      setStatus({ type: 'error', text: e.message || 'Save failed' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="mb-4 rounded-lg border border-brand-primary/20 bg-brand-tint px-4 py-2 text-sm text-green-800">
        Invoice No: <b>{invoiceNo}</b>
      </div>

      {awarded.length > 0 && (
        <div className="mb-4 max-w-2xl">
          <label className={labelClass}>Link to PO</label>
          <select className={inputClass} value={selectedPo} onChange={(e) => handlePoSelect(e.target.value)}>
            <option>None</option>
            {awarded.map((a) => (
              <option key={a.offer_no} value={`${a.offer_no} — ${a.client_name ?? ''} (PO: ${a.po_no ?? ''})`}>
                {a.offer_no} — {a.client_name} (PO: {a.po_no})
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="grid max-w-2xl grid-cols-2 gap-4">
        <div>
          <label className={labelClass}>Invoice Date</label>
          <input type="date" className={inputClass} value={invoiceDate} onChange={(e) => setInvoiceDate(e.target.value)} />
        </div>
        <div>
          <label className={labelClass}>Client Name *</label>
          <ClientCombobox id="invoice-clients" className={inputClass} clients={meta.clients} value={clientName} onChange={setClientName} />
        </div>
        <div>
          <label className={labelClass}>State</label>
          <select className={inputClass} value={state} onChange={(e) => setState(e.target.value)}>
            {meta.states.map((s) => <option key={s}>{s}</option>)}
          </select>
        </div>
        <div>
          <label className={labelClass}>PO No</label>
          <input className={inputClass} value={poNo} onChange={(e) => setPoNo(e.target.value)} />
        </div>
      </div>

      <h3 className="font-display mb-2 mt-6 text-sm font-semibold text-neutral-700">Items</h3>
      <div className="space-y-3">
        {items.map((item, idx) => (
          <div key={idx} className="rounded-lg border border-neutral-200 p-3">
            <div className="grid grid-cols-12 gap-2">
              {productList.length > 0 && (
                <select
                  className={`${inputClass} col-span-4`}
                  value={productList.includes(item.desc) ? item.desc : ''}
                  onChange={(e) => e.target.value && handleProductPick(idx, e.target.value)}
                >
                  <option value="">-- Type manually --</option>
                  {productList.map((p) => <option key={p}>{p}</option>)}
                </select>
              )}
              <input
                className={`${inputClass} ${productList.length > 0 ? 'col-span-3' : 'col-span-5'}`}
                placeholder="Product/Description"
                value={item.desc}
                onChange={(e) => updateItem(idx, { desc: e.target.value })}
              />
              <input type="number" className={`${inputClass} col-span-2`} placeholder="Qty" value={item.qty} onChange={(e) => updateItem(idx, { qty: Number(e.target.value) })} />
              <input className={`${inputClass} col-span-2`} placeholder="Unit" value={item.unit} onChange={(e) => updateItem(idx, { unit: e.target.value })} />
              <input type="number" className={`${inputClass} col-span-2`} placeholder="Rate" value={item.rate} onChange={(e) => updateItem(idx, { rate: Number(e.target.value) })} />
              <button onClick={() => setItems((its) => its.filter((_, i) => i !== idx))} className="col-span-1 flex items-center justify-center rounded-lg text-red-500 hover:bg-red-50" type="button">
                <Trash2 size={16} />
              </button>
            </div>
            {item.stock !== undefined && (
              <p className={`mt-1 text-xs ${item.stock > 0 && item.qty > item.stock ? 'font-medium text-red-600' : 'text-neutral-500'}`}>
                {item.stock > 0 && item.qty > item.stock
                  ? `⚠️ Low stock! Available: ${item.stock.toLocaleString('en-IN')} ${item.unit}`
                  : `Stock available: ${item.stock.toLocaleString('en-IN')} ${item.unit} | Amount: ${formatRupees(item.qty * item.rate)}`}
              </p>
            )}
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={() => setItems((its) => [...its, { desc: '', qty: 1, unit: 'Nos', rate: 0 }])}
        className="mt-2 flex items-center gap-1 rounded-lg border border-brand-primary/30 px-3 py-1.5 text-xs font-medium text-green-800 hover:bg-brand-tint"
      >
        <Plus size={14} /> Add Item
      </button>

      <div className="mt-4 flex max-w-md items-center gap-4">
        <label className="flex items-center gap-2 text-sm text-neutral-600">
          <input type="checkbox" checked={gstApplicable} onChange={(e) => setGstApplicable(e.target.checked)} />
          GST Applicable?
        </label>
        {gstApplicable && (
          <select className={`${inputClass} w-28`} value={gstRate} onChange={(e) => setGstRate(Number(e.target.value))}>
            {GST_RATES.map((r) => <option key={r} value={r}>{r}%</option>)}
          </select>
        )}
      </div>

      <h4 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wide text-neutral-500">GST Calculation</h4>
      {gstApplicable ? (
        <GstBreakdown value={subtotal} state={state} gstPct={effectiveGstPct} />
      ) : (
        <p className="mb-4 max-w-md text-sm font-semibold text-neutral-700">Subtotal (No GST): {formatRupees(subtotal)}</p>
      )}

      <button onClick={handleSubmit} disabled={saving} className="mt-2 w-full max-w-md rounded-lg bg-brand-primary py-2.5 text-sm font-medium text-white disabled:opacity-50">
        {saving ? 'Saving…' : 'Save Invoice'}
      </button>
      {status && <p className={`mt-3 text-sm ${status.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{status.text}</p>}
    </div>
  )
}

function InvoiceListTab() {
  const [invoices, setInvoices] = useState<any[]>([])
  useEffect(() => {
    apiGet<{ invoices: any[] }>('/api/invoices').then((r) => setInvoices(r.invoices))
  }, [])

  if (invoices.length === 0) return <p className="text-sm text-neutral-500">No invoices yet.</p>

  const totalBilled = invoices.reduce((s, i) => s + (i.grand_total ?? 0), 0)
  const totalGst = invoices.reduce((s, i) => s + (i.gst_amount ?? 0), 0)

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
          <div className="text-lg font-semibold tabular-nums text-neutral-800">{invoices.length}</div>
          <div className="text-xs text-neutral-500">Total Invoices</div>
        </div>
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
          <div className="text-lg font-semibold tabular-nums text-neutral-800">{formatRupees(totalBilled)}</div>
          <div className="text-xs text-neutral-500">Total Billed</div>
        </div>
        <div className="rounded-lg border border-neutral-200 bg-white p-3 text-center shadow-sm">
          <div className="text-lg font-semibold tabular-nums text-neutral-800">{formatRupees(totalGst)}</div>
          <div className="text-xs text-neutral-500">Total GST</div>
        </div>
      </div>
      <div className="space-y-2">
        {invoices.map((inv) => (
          <div key={inv.invoice_no} className="rounded-lg border border-neutral-200 p-3 text-sm">
            <b>{inv.invoice_no}</b> — {inv.client_name} — {formatRupees(inv.grand_total)}
            <span className="ml-2 text-xs text-neutral-400">{inv.invoice_date}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function PrintInvoiceTab() {
  const [invoices, setInvoices] = useState<any[]>([])
  const [selected, setSelected] = useState('')

  useEffect(() => {
    apiGet<{ invoices: any[] }>('/api/invoices').then((r) => {
      setInvoices(r.invoices)
      if (r.invoices.length > 0) setSelected(r.invoices[0].invoice_no)
    })
  }, [])

  if (invoices.length === 0) return <p className="text-sm text-neutral-500">No invoices yet.</p>

  const inv = invoices.find((i) => i.invoice_no === selected)

  function buildHtml(inv: any): string {
    const itemsHtml = (inv.items ?? [])
      .map(
        (it: Item, j: number) =>
          `<tr><td>${j + 1}</td><td>${it.desc}</td><td>${it.qty}</td><td>${it.unit}</td><td>Rs ${it.rate.toLocaleString('en-IN')}</td><td>Rs ${(it.qty * it.rate).toLocaleString('en-IN')}</td></tr>`
      )
      .join('')
    return `<html><head><style>body{font-family:Arial;margin:40px;}h1{color:#052e16;border-bottom:3px solid #16a34a;padding-bottom:10px;}table{width:100%;border-collapse:collapse;}th{background:#052e16;color:white;padding:8px;}td{padding:7px;border-bottom:1px solid #e5e7eb;}.total{font-size:1.3rem;font-weight:bold;color:#052e16;text-align:right;}</style></head><body>
    <h1>PERMAWELD PVT LTD — TAX INVOICE</h1>
    <p><b>Invoice:</b> ${inv.invoice_no} | <b>Date:</b> ${inv.invoice_date} | <b>PO:</b> ${inv.po_no ?? ''}</p>
    <p><b>Client:</b> ${inv.client_name} | <b>State:</b> ${inv.state ?? ''}</p>
    <table><tr><th>#</th><th>Description</th><th>Qty</th><th>Unit</th><th>Rate</th><th>Amount</th></tr>${itemsHtml}</table>
    <br><p>Subtotal: Rs ${(inv.subtotal ?? 0).toLocaleString('en-IN')} | GST (${inv.gst_type ?? ''}): Rs ${(inv.gst_amount ?? 0).toLocaleString('en-IN')}</p>
    <p class="total">GRAND TOTAL: Rs ${(inv.grand_total ?? 0).toLocaleString('en-IN')}</p></body></html>`
  }

  function handleDownload() {
    if (!inv) return
    const html = buildHtml(inv)
    const blob = new Blob([html], { type: 'text/html' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Invoice_${inv.invoice_no}.html`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div>
      <div className="mb-4 max-w-md">
        <label className={labelClass}>Select Invoice</label>
        <select className={inputClass} value={selected} onChange={(e) => setSelected(e.target.value)}>
          {invoices.map((i) => <option key={i.invoice_no} value={i.invoice_no}>{i.invoice_no}</option>)}
        </select>
      </div>
      {inv && (
        <>
          <div className="mb-3 max-w-3xl overflow-x-auto rounded-lg border border-neutral-200 bg-white shadow-sm">
            <iframe title="invoice-preview" className="h-[500px] w-full" srcDoc={buildHtml(inv)} />
          </div>
          <button onClick={handleDownload} className="rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white">
            Download Invoice
          </button>
          <p className="mt-2 text-xs text-neutral-500">💡 Open → Ctrl+P → Save as PDF</p>
        </>
      )}
    </div>
  )
}

export function Invoices() {
  return (
    <div>
      <TopBar title="Invoices" subtitle="Create sales invoices — auto-deducts stock" />
      <Tabs defaultValue="new">
        <TabsList>
          <TabsTrigger value="new">New Invoice</TabsTrigger>
          <TabsTrigger value="list">All Invoices</TabsTrigger>
          <TabsTrigger value="print">Print</TabsTrigger>
        </TabsList>
        <TabsContent value="new">
          <NewInvoiceTab />
        </TabsContent>
        <TabsContent value="list">
          <InvoiceListTab />
        </TabsContent>
        <TabsContent value="print">
          <PrintInvoiceTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
