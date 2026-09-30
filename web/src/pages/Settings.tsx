import { useEffect, useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiGet, apiPost } from '../lib/apiClient'

const inputClass = 'w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary'
const labelClass = 'mb-1 block text-xs font-medium text-neutral-600'

function WhatsAppTab() {
  const [config, setConfig] = useState<Record<string, string>>({})
  const [status, setStatus] = useState<any>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')

  function refresh() {
    apiGet<{ config: Record<string, string>; status: any }>('/api/settings/whatsapp').then((r) => {
      setConfig(r.config)
      setStatus(r.status)
    })
  }
  useEffect(refresh, [])

  async function handleSave() {
    setSaving(true)
    setMessage('')
    try {
      await apiPost('/api/settings/whatsapp', form)
      setMessage('Saved!')
      setForm({})
      refresh()
    } finally {
      setSaving(false)
    }
  }

  const fields = [
    { key: 'WHATSAPP_TO', label: 'Recipient Phone (with country code)' },
    { key: 'TWILIO_ACCOUNT_SID', label: 'Twilio Account SID' },
    { key: 'TWILIO_AUTH_TOKEN', label: 'Twilio Auth Token' },
    { key: 'TWILIO_WHATSAPP_FROM', label: 'Twilio WhatsApp From' },
    { key: 'GREENAPI_ID', label: 'Green API Instance ID' },
    { key: 'GREENAPI_TOKEN', label: 'Green API Token' },
    { key: 'WHATSAPP_PHONE', label: 'CallMeBot Phone' },
    { key: 'WHATSAPP_APIKEY', label: 'CallMeBot API Key' },
  ]

  return (
    <div>
      {status && (
        <p className="mb-4 rounded-lg border border-neutral-200 bg-neutral-50 px-4 py-2 text-sm">
          Active provider: <b>{status.active_provider}</b>{' '}
          {!status.any_configured && '— none configured yet'}
        </p>
      )}
      <div className="grid max-w-xl grid-cols-2 gap-4">
        {fields.map((f) => (
          <div key={f.key}>
            <label className={labelClass}>{f.label}</label>
            <input
              className={inputClass}
              placeholder={config[f.key] || 'Not set'}
              value={form[f.key] ?? ''}
              onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
            />
          </div>
        ))}
      </div>
      <p className="mt-2 max-w-xl text-xs text-neutral-400">Leave a field blank to keep its current value. Priority order: Twilio → Green API → CallMeBot.</p>
      <button onClick={handleSave} disabled={saving} className="mt-3 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
        {saving ? 'Saving…' : 'Save'}
      </button>
      {message && <p className="mt-2 text-sm text-green-700">{message}</p>}
    </div>
  )
}

function EmailTab() {
  const [config, setConfig] = useState<Record<string, string>>({})
  const [form, setForm] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')

  function refresh() {
    apiGet<{ config: Record<string, string> }>('/api/settings/email').then((r) => setConfig(r.config))
  }
  useEffect(refresh, [])

  async function handleSave() {
    setSaving(true)
    setMessage('')
    try {
      await apiPost('/api/settings/email', form)
      setMessage('Saved!')
      setForm({})
      refresh()
    } finally {
      setSaving(false)
    }
  }

  const fields = [
    { key: 'GMAIL_USER', label: 'Gmail SMTP Sender Address' },
    { key: 'GMAIL_APP_PASSWORD', label: 'Gmail App Password' },
    { key: 'ALERT_TO_EMAIL', label: 'Alert Recipient Email' },
    { key: 'REPORT_EMAIL_TO', label: 'Report Recipients (comma-separated)' },
  ]

  return (
    <div>
      <div className="grid max-w-xl grid-cols-1 gap-4">
        {fields.map((f) => (
          <div key={f.key}>
            <label className={labelClass}>{f.label}</label>
            <input
              className={inputClass}
              placeholder={config[f.key] || 'Not set'}
              value={form[f.key] ?? ''}
              onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
            />
          </div>
        ))}
      </div>
      <p className="mt-2 max-w-xl text-xs text-neutral-400">Leave a field blank to keep its current value.</p>
      <button onClick={handleSave} disabled={saving} className="mt-3 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
        {saving ? 'Saving…' : 'Save'}
      </button>
      {message && <p className="mt-2 text-sm text-green-700">{message}</p>}
    </div>
  )
}

function ScheduleTab() {
  const [data, setData] = useState<any>(null)
  const [running, setRunning] = useState<string | null>(null)

  function refresh() {
    apiGet('/api/scheduler/status').then(setData)
  }
  useEffect(refresh, [])

  async function handleRunNow(job: string) {
    setRunning(job)
    try {
      await apiFetch(`/api/scheduler/run/${job}`, { method: 'POST' })
      refresh()
    } finally {
      setRunning(null)
    }
  }

  if (!data) return <p className="text-sm text-neutral-500">Loading…</p>

  const jobLabels: Record<string, string> = {
    dailyAlertCheck: 'Daily Alert Check (9:00 AM)',
    eveningSummary: 'Evening Summary (6:00 PM)',
    autoStockReport: 'Auto Stock Report (Monday 8:00 AM)',
  }

  return (
    <div className="space-y-3">
      {Object.entries(jobLabels).map(([job, label]) => {
        const s = data.status[job]
        return (
          <div key={job} className="flex items-center justify-between rounded-lg border border-neutral-200 p-3 text-sm">
            <div>
              <b>{label}</b>
              <p className="text-xs text-neutral-400">
                Last run: {s.lastRun ? new Date(s.lastRun).toLocaleString('en-IN') : 'Never'}
                {s.lastResult && ` — ${s.lastResult}`}
              </p>
            </div>
            <button
              onClick={() => handleRunNow(job)}
              disabled={running === job}
              className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-50 disabled:opacity-50"
            >
              {running === job ? 'Running…' : 'Run Now'}
            </button>
          </div>
        )
      })}
    </div>
  )
}

export function Settings() {
  return (
    <div>
      <TopBar title="Settings" subtitle="WhatsApp, email, and scheduled job configuration" />
      <Tabs defaultValue="whatsapp">
        <TabsList>
          <TabsTrigger value="whatsapp">WhatsApp</TabsTrigger>
          <TabsTrigger value="email">Email</TabsTrigger>
          <TabsTrigger value="schedule">Scheduled Jobs</TabsTrigger>
        </TabsList>
        <TabsContent value="whatsapp">
          <WhatsAppTab />
        </TabsContent>
        <TabsContent value="email">
          <EmailTab />
        </TabsContent>
        <TabsContent value="schedule">
          <ScheduleTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
