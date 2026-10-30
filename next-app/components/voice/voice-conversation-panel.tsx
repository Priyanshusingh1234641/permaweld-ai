"use client";
import { Loader2, Mic, MicOff, RotateCw, Square, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useVoiceConversation } from "@/hooks/use-voice-conversation";
import type { ConversationState } from "@/types/voice";
import { isValidUiAction } from "@/lib/actions/action-registry";
import { UiActionCard } from "@/components/chat/ui-action-card";

// Phase 62 — Continuous Voice Conversation Mode. Pure display + controls
// over useVoiceConversation()'s state machine; no recognition, matching,
// RBAC, or data-fetching logic lives here — that's all in
// use-voice-commands.ts (reused unchanged) and use-voice-conversation.ts
// (the new continuous-mode layer on top of it). Every state below is
// honest: "speaking" only renders once the TTS utterance's own onstart
// fires (via useVoiceCommands' isSpeaking), never guessed from a timer.
const STATE_COPY: Record<ConversationState, { icon: React.ComponentType<{ className?: string }>; label: string; tone: string; pulse?: boolean }> = {
  stopped: { icon: Mic, label: "Conversation mode is off", tone: "text-muted-foreground" },
  listening: { icon: Mic, label: "Listening…", tone: "text-danger", pulse: true },
  processing: { icon: Loader2, label: "Thinking…", tone: "text-muted-foreground" },
  speaking: { icon: Volume2, label: "Speaking…", tone: "text-success", pulse: true },
  muted: { icon: MicOff, label: "Muted — mic is off", tone: "text-muted-foreground" },
  reconnecting: { icon: RotateCw, label: "Reconnecting…", tone: "text-warning" },
};

export function VoiceConversationPanel() {
  const conversation = useVoiceConversation();
  const copy = STATE_COPY[conversation.conversationState];
  const Icon = copy.icon;

  if (!conversation.isSupported) {
    return (
      <div className="rounded-[var(--radius-control)] border border-accent/20 bg-surface-muted/40 p-3 text-xs text-muted-foreground">
        Continuous conversation mode needs voice recognition, which this browser does not support.
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-[var(--radius-control)] border border-accent/20 bg-surface-muted/40 p-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-foreground">Continuous Conversation Mode</p>
        <div className={`flex items-center gap-1.5 text-xs font-medium ${copy.tone}`}>
          <Icon className={conversation.conversationState === "processing" || conversation.conversationState === "reconnecting" ? "size-3.5 animate-spin" : copy.pulse ? "size-3.5 animate-pulse" : "size-3.5"} />
          <span>{copy.label}</span>
        </div>
      </div>

      {conversation.transcript && conversation.isActive && (
        <p className="text-xs text-muted-foreground">
          You said: <span className="italic text-foreground">&ldquo;{conversation.transcript}&rdquo;</span>
        </p>
      )}

      {conversation.lastResult?.responseText && (
        <p className="text-xs text-foreground">{conversation.lastResult.responseText}</p>
      )}

      {/* Phase 75 — same ui_actions, same two-gate validation, same
          UiActionCard as voice-transcript.tsx — conversation.lastResult
          is the identical VoiceCommandResult useVoiceCommands() already
          produces (useVoiceConversation re-exposes it unchanged), so no
          new data plumbing was needed here either. */}
      {conversation.lastResult?.aiChatResult?.ui_actions && conversation.lastResult.aiChatResult.ui_actions.filter(isValidUiAction).length > 0 && (
        <div className="flex flex-wrap gap-2">
          {conversation.lastResult.aiChatResult.ui_actions.filter(isValidUiAction).map((action, i) => (
            <UiActionCard key={i} action={action} />
          ))}
        </div>
      )}

      {conversation.errorMessage && <p className="text-xs text-danger">{conversation.errorMessage}</p>}

      {!conversation.isActive ? (
        <Button onClick={conversation.startConversation} className="w-full" size="sm">
          Start Continuous Conversation
        </Button>
      ) : (
        <div className="flex gap-2">
          <Button variant="outline" size="sm" className="flex-1" onClick={conversation.toggleMute}>
            {conversation.isMuted ? (
              <>
                <Mic className="mr-1.5 size-3.5" /> Unmute
              </>
            ) : (
              <>
                <MicOff className="mr-1.5 size-3.5" /> Mute
              </>
            )}
          </Button>
          <Button variant="destructive" size="sm" className="flex-1" onClick={conversation.endConversation}>
            <Square className="mr-1.5 size-3.5" /> End Conversation
          </Button>
        </div>
      )}

      <p className="text-xs text-muted-foreground">
        Speaks and listens continuously — no need to click the mic between questions. Speaking while the assistant is
        talking will interrupt it. Transcripts are kept only for this browser session (never saved permanently, never
        recorded as audio).
      </p>
    </div>
  );
}
