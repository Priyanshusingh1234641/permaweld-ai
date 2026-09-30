"use client";
import * as React from "react";
import { Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils/cn";
import { apiPost } from "@/lib/api/client";

export interface ChatMessage {
  role: "user" | "ai";
  text: string;
}

// Shared port of the chat-widget pattern repeated across Accounts' "CA
// Chat", Tally's "AI Chat", and GlobalSearch/RAG Search — same message
// list + input + "history" round-trip shape, generalized to any endpoint
// that accepts {query/message, history} and returns {answer} (matching
// every one of those three real endpoints' actual response shape).
export function AgentChat({
  endpoint,
  bodyKey = "query",
  placeholder = "Ask a question…",
  suggestions,
  emptyHint,
}: {
  endpoint: string;
  bodyKey?: "query" | "message";
  placeholder?: string;
  suggestions?: string[];
  emptyHint?: string;
}) {
  const [messages, setMessages] = React.useState<ChatMessage[]>([]);
  const [input, setInput] = React.useState("");
  const [loading, setLoading] = React.useState(false);

  async function submit(text: string) {
    if (!text.trim() || loading) return;
    const history = messages;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setLoading(true);
    try {
      const res = await apiPost<{ answer: string }>(endpoint, { [bodyKey]: text, history });
      setMessages((m) => [...m, { role: "ai", text: res.answer }]);
    } catch {
      setMessages((m) => [...m, { role: "ai", text: "Sorry, something went wrong answering that." }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-[480px] flex-col">
      {messages.length === 0 && suggestions && suggestions.length > 0 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {suggestions.slice(0, 5).map((q) => (
            <button
              key={q}
              onClick={() => submit(q)}
              className="rounded-full border border-accent/30 bg-accent-soft px-3 py-1 text-xs text-accent-foreground hover:bg-accent-soft/70"
            >
              {q}
            </button>
          ))}
        </div>
      )}
      <div className="flex-1 space-y-3 overflow-y-auto rounded-[var(--radius-card)] border border-border bg-surface p-4">
        {messages.length === 0 && !suggestions && emptyHint && (
          <p className="text-sm text-muted-foreground">{emptyHint}</p>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            className={cn(
              "max-w-[80%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm",
              m.role === "user"
                ? "ml-auto rounded-br-md border border-accent/20 bg-accent-soft text-accent-foreground"
                : "rounded-bl-md border border-border bg-surface-muted text-foreground"
            )}
          >
            {m.text}
          </div>
        ))}
        {loading && (
          <div className="rounded-2xl rounded-bl-md border border-border bg-surface-muted px-4 py-2.5 text-sm text-muted-foreground">
            Thinking…
          </div>
        )}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(input);
        }}
        className="mt-3 flex gap-2"
      >
        <Input placeholder={placeholder} value={input} onChange={(e) => setInput(e.target.value)} className="flex-1" />
        <Button type="submit" disabled={loading} size="icon">
          <Send className="size-4" />
        </Button>
      </form>
    </div>
  );
}
