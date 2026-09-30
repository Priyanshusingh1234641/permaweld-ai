import { useEffect, useState } from 'react'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet, apiPost } from '../lib/apiClient'

async function downloadReport(path: string, filename: string) {
  const res = await apiFetch(path)
  if (!res.ok) throw new Error('Report generation failed')
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

function ReportCard({ title, description, onDownload }: { title: string; description: string; onDownload: () => Promise<void> }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleClick() {
    setLoading(true)
    setError('')
    try {
      await onDownload()
    } catch {
      setError('Failed to generate report')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="rounded-2xl border border-neutral-200 bg-white p-5">
      <h3 className="font-display text-sm font-semibold text-neutral-700">{title}</h3>
      <p className="mt-1 text-xs text-neutral-500">{description}</p>
      <button
        onClick={handleClick}
        disabled={loading}
        className="mt-3 rounded-lg bg-brand-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
      >
        {loading ? 'Generating…' : 'Download PDF'}
      </button>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </div>
  )
}

function SendStockReport() {
  const [whatsappStatus, setWhatsappStatus] = useState<{ any_configured: boolean; active_provider: string } | null>(null)
  const [sendEmail, setSendEmail] = useState(true)
  const [sendWhatsapp, setSendWhatsapp] = useState(false)
  const [sending, setSending] = useState(false)
  const [result, setResult] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  useEffect(() => {
    apiGet<typeof whatsappStatus>('/api/notifications/whatsapp-status').then(setWhatsappStatus)
  }, [])

  async function handleSend() {
    const confirmed = confirm(
      `This will send a REAL ${sendEmail ? 'email' : ''}${sendEmail && sendWhatsapp ? ' and ' : ''}${sendWhatsapp ? 'WhatsApp message' : ''} to your configured recipients. Continue?`
    )
    if (!confirmed) return

    setSending(true)
    setResult(null)
    try {
      const res = await apiPost<{ email?: { success: boolean }; whatsapp?: { success: boolean } }>('/api/notifications/send-stock-report', {
        send_email: sendEmail,
        send_whatsapp: sendWhatsapp,
      })
      const parts = []
      if (res.email) parts.push(`Email: ${res.email.success ? 'sent' : 'failed'}`)
      if (res.whatsapp) parts.push(`WhatsApp: ${res.whatsapp.success ? 'sent' : 'failed'}`)
      setResult({ type: 'success', text: parts.join(', ') || 'Done' })
    } catch {
      setResult({ type: 'error', text: 'Send failed' })
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="mb-6 rounded-2xl border border-neutral-200 bg-white p-5">
      <h3 className="font-display text-sm font-semibold text-neutral-700">Send Stock Report</h3>
      <p className="mt-1 text-xs text-neutral-500">
        Sends the stock report as a real email (Gmail) and/or WhatsApp message
        {whatsappStatus && ` — active provider: ${whatsappStatus.active_provider}`}.
      </p>
      <div className="mt-3 flex items-center gap-4 text-sm">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={sendEmail} onChange={(e) => setSendEmail(e.target.checked)} />
          Email
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={sendWhatsapp} onChange={(e) => setSendWhatsapp(e.target.checked)} disabled={!whatsappStatus?.any_configured} />
          WhatsApp {!whatsappStatus?.any_configured && '(not configured)'}
        </label>
      </div>
      <button
        onClick={handleSend}
        disabled={sending || (!sendEmail && !sendWhatsapp)}
        className="mt-3 rounded-lg bg-brand-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
      >
        {sending ? 'Sending…' : 'Send Now'}
      </button>
      {result && <p className={`mt-2 text-xs ${result.type === 'success' ? 'text-green-700' : 'text-red-600'}`}>{result.text}</p>}
    </div>
  )
}

export function Reports() {
  return (
    <div>
      <TopBar title="Reports" subtitle="Generate PDF business reports" />

      <SendStockReport />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <ReportCard
          title="Full Business Report"
          description="Sales, Billing, Tender, and Stock — complete snapshot"
          onDownload={() => downloadReport('/api/reports/full', 'Permaweld_Full_Report.pdf')}
        />
        <ReportCard
          title="Stock Report"
          description="Category-wise stock levels and alerts"
          onDownload={() => downloadReport('/api/reports/stock', 'Permaweld_Stock_Report.pdf')}
        />
        <ReportCard
          title="Dispatch Report"
          description="Recent dispatch activity"
          onDownload={() => downloadReport('/api/reports/dispatch', 'Permaweld_Dispatch_Report.pdf')}
        />
        <ReportCard
          title="Billing Report"
          description="Invoices, payments, and outstanding"
          onDownload={() => downloadReport('/api/reports/billing', 'Permaweld_Billing_Report.pdf')}
        />
        <ReportCard
          title="Monthly Report"
          description="Current month's business summary"
          onDownload={() => downloadReport('/api/reports/monthly', 'Permaweld_Monthly_Report.pdf')}
        />
      </div>
    </div>
  )
}
