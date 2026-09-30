import { ScrollArea } from "@/components/ui/scroll-area";
import { EmptyState } from "@/components/shared/state-views";
import { History } from "lucide-react";
import type { VoiceHistoryEntry } from "@/types/voice";

// Smart Features Phase 6 — session-only voice command history (in-memory
// Zustand, stores/voice-store.ts; never persisted to a backend — see
// VOICE_COMMAND_IMPLEMENTATION.md's "no unnecessary backend storage" note).
function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
}

export function VoiceHistory({ history }: { history: VoiceHistoryEntry[] }) {
  if (history.length === 0) {
    return <EmptyState icon={History} title="No voice commands yet this session" description="Your recent voice commands will appear here." />;
  }

  return (
    <ScrollArea className="h-48">
      <ul className="space-y-1.5 pr-2">
        {history.map((entry) => (
          <li key={entry.id} className="flex items-start gap-2 text-xs">
            <span className="whitespace-nowrap text-muted-foreground">{formatTime(entry.timestamp)}</span>
            <span className="text-muted-foreground">|</span>
            <span className="flex-1 text-foreground">
              &ldquo;{entry.transcript}&rdquo; — {entry.resultSummary}
            </span>
          </li>
        ))}
      </ul>
    </ScrollArea>
  );
}
