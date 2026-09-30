import { useState } from 'react'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiPost } from '../lib/apiClient'

export function DocReader() {
  const [file, setFile] = useState<File | null>(null)
  const [extracted, setExtracted] = useState<any>(null)
  const [extracting, setExtracting] = useState(false)
  const [status, setStatus] = useState('')

  async function handleExtract() {
    if (!file) return
    setExtracting(true)
    setStatus('')
    try {
      const form = new FormData()
      form.append('file', file)
      const res = await apiFetch('/api/doc-reader/extract', { method: 'POST', body: form })
      if (!res.ok) throw new Error()
      setExtracted(await res.json())
    } catch {
      setStatus('Extraction failed — try a clearer scan/photo.')
    } finally {
      setExtracting(false)
    }
  }

  async function handleSave(target: 'billing' | 'tender') {
    try {
      await apiPost(`/api/doc-reader/save-to-${target}`, { data: extracted })
      setStatus(`Saved to ${target === 'billing' ? 'Billing' : 'Tender'} sheet!`)
    } catch {
      setStatus(`Save failed — ${target}_data.xlsx must already exist`)
    }
  }

  return (
    <div>
      <TopBar title="Document Reader" subtitle="Extract structured data from invoices/POs (PDF or photo)" />

      <div className="flex max-w-xl items-center gap-3">
        <input
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.webp"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-sm"
        />
        <button onClick={handleExtract} disabled={!file || extracting} className="rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
          {extracting ? 'Extracting…' : 'Extract'}
        </button>
      </div>

      {extracted && (
        <div className="mt-6 max-w-2xl rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display mb-3 text-sm font-semibold text-neutral-700">Extracted Data — review before saving</h3>
          <pre className="max-h-96 overflow-auto rounded-lg bg-neutral-50 p-3 text-xs text-neutral-700">{JSON.stringify(extracted, null, 2)}</pre>
          <div className="mt-3 flex gap-2">
            <button onClick={() => handleSave('billing')} className="rounded-lg border border-brand-primary/30 px-3 py-1.5 text-xs text-green-800 hover:bg-brand-tint">
              Save to Billing
            </button>
            <button onClick={() => handleSave('tender')} className="rounded-lg border border-brand-primary/30 px-3 py-1.5 text-xs text-green-800 hover:bg-brand-tint">
              Save to Tender
            </button>
          </div>
        </div>
      )}
      {status && <p className="mt-3 text-sm text-neutral-600">{status}</p>}
    </div>
  )
}
