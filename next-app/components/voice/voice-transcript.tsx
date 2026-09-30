import { AlertTriangle, Ban, CheckCircle2, HelpCircle, Loader2, Mic, MicOff, ShieldAlert, Volume2 } from "lucide-react";
import type { VoiceCommandResult, VoiceRecognitionState } from "@/types/voice";
import type { Role } from "@/types/auth";
import { getAvailableVoiceIntents } from "@/lib/voice/command-intents";

// Phase 16 — role-aware failure-state suggestions. Previously this showed
// a static, hardcoded 5-item list identical for every role (removed in
// Phase 17 once a repo-wide search confirmed it had no other real use —
// see PHASE17_VOICE_CLEANUP_REPORT.md) — a desk4 (Stock-only) user could
// fail a command and be told to try "Show Outstanding," which they don't
// have permission for. getAvailableVoiceIntents() is the same
// role-filtering helper Phase 15's proactive "What can I say?" panel
// already uses (itself built on checkVoicePermission's own real roles
// arrays) — no new permission, no new command, and it already excludes
// every `kind: "blocked"` intent, so a blocked command can never appear
// as a suggestion here.
function titleCase(phrase: string): string {
  return phrase.replace(/\b\w/g, (c) => c.toUpperCase());
}

// Smart Features Phase 6. Every state below is honest — none is faked:
// "success" only ever renders after a real intent match + permission
// check + (for query intents) a real fetched response; "unsupported"/
// "mic-permission-denied"/"error" only ever render when the browser
// itself reported that condition.
const STATE_COPY: Record<VoiceRecognitionState, { icon: React.ComponentType<{ className?: string }>; label: string; tone: string }> = {
  idle: { icon: Mic, label: "🎤 Voice Command", tone: "text-muted-foreground" },
  listening: { icon: Mic, label: "🔴 Listening...", tone: "text-danger" },
  processing: { icon: Loader2, label: "🧠 Understanding command...", tone: "text-muted-foreground" },
  // Phase 27 — a distinct state so the user can tell "answered" apart from
  // "still talking"; label stays empty so it falls back to lastResult's
  // real response text below, exactly like "success" does.
  speaking: { icon: Volume2, label: "", tone: "text-success" },
  success: { icon: CheckCircle2, label: "", tone: "text-success" },
  unknown: { icon: HelpCircle, label: "❓ I couldn't understand that command.", tone: "text-warning" },
  ambiguous: { icon: HelpCircle, label: "", tone: "text-warning" },
  "permission-denied": { icon: ShieldAlert, label: "", tone: "text-danger" },
  blocked: { icon: Ban, label: "", tone: "text-danger" },
  "mic-permission-denied": { icon: MicOff, label: "⚠️ Microphone permission was denied.", tone: "text-danger" },
  unsupported: { icon: AlertTriangle, label: "⚠️ Voice recognition is not available in this browser.", tone: "text-danger" },
  error: { icon: AlertTriangle, label: "⚠️ Voice recognition ran into a problem. Please try again.", tone: "text-danger" },
  empty: { icon: MicOff, label: "No speech detected — please try again.", tone: "text-muted-foreground" },
};

export function VoiceTranscript({
  state,
  transcript,
  lastResult,
  role,
}: {
  state: VoiceRecognitionState;
  transcript: string;
  lastResult: VoiceCommandResult | null;
  role?: Role;
}) {
  const copy = STATE_COPY[state];
  const Icon = copy.icon;
  const suggestions = getAvailableVoiceIntents(role)
    .slice(0, 5)
    .map((intent) => titleCase(intent.triggers[0]));

  return (
    <div className="space-y-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-4">
      <div className={`flex items-center gap-2 text-sm font-medium ${copy.tone}`}>
        <Icon className={state === "processing" ? "size-4 animate-spin" : state === "speaking" ? "size-4 animate-pulse" : "size-4"} />
        <span>{copy.label || lastResult?.responseText}</span>
      </div>

      {transcript && (
        <p className="text-xs text-muted-foreground">
          You said: <span className="italic text-foreground">&ldquo;{transcript}&rdquo;</span>
        </p>
      )}

      {state === "unknown" && suggestions.length > 0 && (
        <div className="pt-1">
          <p className="text-xs font-medium text-muted-foreground">Try one of these:</p>
          <ul className="mt-1 space-y-0.5">
            {suggestions.map((cmd) => (
              <li key={cmd} className="text-xs text-muted-foreground">
                &ldquo;{cmd}&rdquo;
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
