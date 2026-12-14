import { AlertTriangle, Ban, CheckCircle2, HelpCircle, Loader2, Mic, MicOff, ShieldAlert, Volume2 } from "lucide-react";
import type { VoiceCommandResult, VoiceRecognitionState } from "@/types/voice";
import type { Role } from "@/types/auth";
import { getAvailableVoiceIntents } from "@/lib/voice/command-intents";
import { isValidUiAction } from "@/lib/actions/action-registry";
import { UiActionCard } from "@/components/chat/ui-action-card";
import { AnswerBody } from "@/components/chat/answer-body";
import { AnswerCharts } from "@/components/chat/answer-chart";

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
  // PermaBot analyst mode, 2026-12-13 — a PermaBot-answered turn (as
  // opposed to a navigation/permission/blocked outcome) now carries the
  // COMPLETE answer, with its table and suggestions, because the owner's
  // instruction is that a spoken question shows the same full answer on
  // screen as a typed one while only the SPOKEN half is short (see
  // agent_core/llm/system_prompt.py's VOICE_CHANNEL_NOTE). That no
  // longer fits in the one-line status span below, which is sized for
  // "Opening Sales..." — so an answered turn renders through the SAME
  // AnswerBody the text panel uses, and the span falls back to a plain
  // "Answered" label.
  const answeredResult = lastResult?.executionKind === "answered" ? lastResult : null;
  const answerText = answeredResult?.aiChatResult?.answer ?? answeredResult?.responseText ?? "";
  const suggestions = getAvailableVoiceIntents(role)
    .slice(0, 5)
    .map((intent) => titleCase(intent.triggers[0]));

  return (
    <div className="space-y-2 rounded-[var(--radius-control)] border border-accent/20 bg-surface-muted/40 p-4">
      <div className={`flex items-center gap-2 text-sm font-medium ${copy.tone}`}>
        <Icon className={state === "processing" ? "size-4 animate-spin" : state === "speaking" ? "size-4 animate-pulse" : "size-4"} />
        <span>{copy.label || (answeredResult ? "Answered" : lastResult?.responseText)}</span>
      </div>

      {answeredResult && answerText ? (
        <div className="space-y-1.5 rounded-[var(--radius-control)] border border-border bg-card/40 px-3 py-2">
          <AnswerBody text={answerText} provenance={answeredResult.aiChatResult?.provenance} />
          {/* Same placement rule as the text panel: charts go UNDER the
              answer text, never instead of it. Each spec is re-validated
              inside AnswerCharts before rendering. */}
          <AnswerCharts charts={answeredResult.aiChatResult?.charts} />
        </div>
      ) : null}

      {transcript && (
        <p className="text-xs text-muted-foreground">
          You said: <span className="italic text-foreground">&ldquo;{transcript}&rdquo;</span>
        </p>
      )}

      {/* Phase 75 — the SAME ui_actions business-ai-chat-panel.tsx already
          renders, from the SAME askBusinessAi() response (use-voice-
          commands.ts already stores the full AiChatResult as
          lastResult.aiChatResult — see that hook's own "finish(...,
          { ..., aiChatResult: result })" call; only the rendering was
          ever missing here, not the data). Re-validated independently
          via isValidUiAction() before ever reaching UiActionCard — the
          exact same two-step gate the text panel uses, never a shortcut
          for voice. UiActionCard itself is reused completely unchanged:
          no second navigation/download mechanism, no second history
          recording. Existing spoken-response behavior (responseText /
          text-to-speech) is untouched — this only adds a visual action
          alongside it. */}
      {lastResult?.aiChatResult?.ui_actions && lastResult.aiChatResult.ui_actions.filter(isValidUiAction).length > 0 && (
        <div className="flex flex-wrap gap-2 pt-1">
          {lastResult.aiChatResult.ui_actions.filter(isValidUiAction).map((action, i) => (
            <UiActionCard key={i} action={action} />
          ))}
        </div>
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
