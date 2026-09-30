import { Send } from 'lucide-react'
import { useState } from 'react'
import { TopBar } from '../components/TopBar'
import { apiPost } from '../lib/apiClient'
import { cn } from '../lib/utils'

interface ChatMessage {
  role: 'user' | 'ai'
  text: string
}

export function GlobalSearch() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!query.trim() || loading) return

    const userMessage: ChatMessage = { role: 'user', text: query }
    const history = messages
    setMessages((m) => [...m, userMessage])
    setQuery('')
    setLoading(true)

    try {
      const res = await apiPost<{ answer: string }>('/api/search', { query: userMessage.text, history })
      setMessages((m) => [...m, { role: 'ai', text: res.answer }])
    } catch {
      setMessages((m) => [...m, { role: 'ai', text: 'Sorry, something went wrong answering that.' }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <TopBar title="AI Business Assistant" subtitle="Ask anything — instant answers from your real business data" />

      <div className="flex-1 space-y-3 overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-4">
        {messages.length === 0 && (
          <p className="text-sm text-neutral-400">Try: "total revenue this year" or "stock status of OMEGA"</p>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            className={cn(
              'max-w-[80%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm',
              m.role === 'user'
                ? 'ml-auto rounded-br-md border border-brand-primary/20 bg-brand-tint text-green-900'
                : 'rounded-bl-md border border-indigo-100 bg-gradient-to-br from-indigo-50 to-white text-neutral-800'
            )}
          >
            {m.text}
          </div>
        ))}
        {loading && (
          <div className="rounded-2xl rounded-bl-md border border-indigo-100 bg-indigo-50 px-4 py-2.5 text-sm text-indigo-400">
            Thinking…
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="mt-4 flex gap-2">
        <input
          className="flex-1 rounded-lg border border-neutral-200 px-4 py-2.5 text-sm outline-none focus:border-brand-primary"
          placeholder="Ask about sales, stock, billing, tenders…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button
          type="submit"
          disabled={loading}
          className="flex items-center gap-2 rounded-lg bg-brand-primary px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          <Send size={16} />
        </button>
      </form>
    </div>
  )
}
