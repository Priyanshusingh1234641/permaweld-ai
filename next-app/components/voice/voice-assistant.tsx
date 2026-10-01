"use client";
import { Volume2, VolumeX } from "lucide-react";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { useVoiceStore } from "@/stores/voice-store";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceCommands } from "@/hooks/use-voice-commands";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";
import { useVoiceWelcome } from "@/hooks/use-voice-welcome";
import { VoiceCommandButton } from "./voice-command-button";
import { VoiceTranscript } from "./voice-transcript";
import { VoiceFeedback } from "./voice-feedback";
import { VoiceHistory } from "./voice-history";
import { VoiceHelp } from "./voice-help";
import { VoiceConversationPanel } from "./voice-conversation-panel";

// Smart Features Phase 6 — the premium Voice Assistant, mounted once in
// app/(dashboard)/layout.tsx (the same place CommandBar already lives).
// The floating mic button opens this panel; recognition/matching/
// permission/execution all happen in useVoiceCommands(), this component
// only renders whatever state that hook reports — nothing here decides an
// intent or fetches business data itself.
export function VoiceAssistant() {
  const open = useVoiceStore((s) => s.assistantOpen);
  const setOpen = useVoiceStore((s) => s.setAssistantOpen);
  const history = useVoiceStore((s) => s.history);

  const voice = useVoiceCommands();
  const { voiceResponseEnabled, setVoiceResponseEnabled } = useVoicePreferences();
  const welcome = useVoiceWelcome();
  const role = useAuthStore((s) => s.user?.role);

  function handleOpenChange(next: boolean) {
    setOpen(next);
    if (!next) voice.reset();
  }

  return (
    <>
      <VoiceCommandButton state={voice.state} onClick={() => setOpen(true)} />

      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent className="max-w-md">
          <DialogTitle>🎤 Ask Permaweld</DialogTitle>
          <DialogDescription>Real navigation and business data only — nothing here is fabricated.</DialogDescription>

          <div className="space-y-4">
            {!voice.isSupported ? (
              <VoiceTranscript state="unsupported" transcript="" lastResult={null} role={role} />
            ) : (
              <>
                <VoiceTranscript state={voice.state} transcript={voice.transcript} lastResult={voice.lastResult} role={role} />
                {voice.lastResult && <VoiceFeedback result={voice.lastResult} />}
                <Button onClick={voice.startListening} disabled={voice.state === "listening" || voice.state === "processing"} className="w-full">
                  {voice.state === "listening" ? "Listening…" : "Start Voice Command"}
                </Button>
                {/* Phase 52 Section 15/17 — reliable stop + replay, always
                    available whenever there is something to stop/replay,
                    independent of whether the mic is currently listening. */}
                {(voice.isSpeaking || voice.lastResult) && (
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" className="flex-1" onClick={voice.stopSpeaking} disabled={!voice.isSpeaking}>
                      Stop Speaking
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      className="flex-1"
                      onClick={voice.replay}
                      disabled={!voice.lastResult || !voice.speechSynthesisSupported}
                    >
                      Replay
                    </Button>
                  </div>
                )}

                <div className="border-t border-border pt-3">
                  <VoiceConversationPanel />
                </div>
              </>
            )}

            <div className="space-y-2 border-t border-border pt-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-foreground">{welcome.message}</p>
                  <p className="text-xs text-muted-foreground">
                    {welcome.speechSupported ? welcome.voicePreferenceLabel : "Text-to-speech is not available in this browser."}
                  </p>
                </div>
                <Button size="sm" variant="outline" onClick={welcome.speakWelcome} disabled={!welcome.speechSupported}>
                  Play Welcome
                </Button>
              </div>

              <label className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Auto-play greeting on login</span>
                <Switch checked={welcome.autoGreetingEnabled} onCheckedChange={welcome.setAutoGreetingEnabled} disabled={!welcome.speechSupported} />
              </label>
              <label className="flex items-center justify-between text-xs text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  {voiceResponseEnabled ? <Volume2 className="size-3.5" /> : <VolumeX className="size-3.5" />}
                  Voice Response (speak answers aloud)
                </span>
                <Switch checked={voiceResponseEnabled} onCheckedChange={setVoiceResponseEnabled} disabled={!welcome.speechSupported} />
              </label>
            </div>

            <VoiceHelp />

            <div className="border-t border-border pt-3">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Command History (this session)</p>
              <VoiceHistory history={history} />
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
