import { useState } from 'react'
import { TopBar } from '../components/TopBar'
import { apiFetch, apiPost } from '../lib/apiClient'

export function PresentationMaker() {
  const [topic, setTopic] = useState('')
  const [numSlides, setNumSlides] = useState(8)
  const [content, setContent] = useState<any>(null)
  const [generating, setGenerating] = useState(false)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState('')

  async function handleGenerateContent() {
    if (!topic) return
    setGenerating(true)
    setError('')
    try {
      setContent(await apiPost('/api/presentation/generate-content', { topic, num_slides: numSlides }))
    } catch {
      setError('Failed to generate content')
    } finally {
      setGenerating(false)
    }
  }

  async function handleDownload() {
    setBuilding(true)
    try {
      const res = await apiFetch('/api/presentation/build', { method: 'POST', body: JSON.stringify({ content }) })
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${(content.title || 'Presentation').replace(/\s+/g, '_')}.pptx`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      setError('Failed to build presentation')
    } finally {
      setBuilding(false)
    }
  }

  return (
    <div>
      <TopBar title="Presentation Maker" subtitle="AI-generated PowerPoint from any topic" />

      <div className="flex max-w-xl gap-3">
        <input
          className="flex-1 rounded-lg border border-neutral-200 px-3 py-2 text-sm outline-none focus:border-brand-primary"
          placeholder="Topic, e.g. Q2 Sales Review"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
        />
        <input
          type="number"
          min={3}
          max={20}
          className="w-24 rounded-lg border border-neutral-200 px-3 py-2 text-sm"
          value={numSlides}
          onChange={(e) => setNumSlides(Number(e.target.value))}
        />
        <button onClick={handleGenerateContent} disabled={generating || !topic} className="rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
          {generating ? 'Generating…' : 'Generate'}
        </button>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}

      {content && (
        <div className="mt-6 max-w-2xl rounded-2xl border border-neutral-200 bg-white p-5">
          <h3 className="font-display text-lg font-semibold text-neutral-800">{content.title}</h3>
          <p className="mb-3 text-sm text-neutral-500">{content.subtitle}</p>
          <div className="space-y-3">
            {content.slides?.map((s: any, i: number) => (
              <div key={i} className="rounded-lg border border-neutral-100 bg-neutral-50 p-3 text-sm">
                <b>{s.title}</b>
                {s.bullets && (
                  <ul className="mt-1 list-disc pl-5 text-neutral-600">
                    {s.bullets.map((b: string, j: number) => (
                      <li key={j}>{b}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
          <button onClick={handleDownload} disabled={building} className="mt-4 rounded-lg bg-brand-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
            {building ? 'Building…' : 'Download PPTX'}
          </button>
        </div>
      )}
    </div>
  )
}
