"use client";
import * as React from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";
import { getAvailableVoiceIntents } from "@/lib/voice/command-intents";

// Phase 15 — Voice Discoverability Audit. Proactively answers "what can I
// say," role-filtered from the real VOICE_INTENTS/roles data (the same
// arrays checkVoicePermission and command-matcher already use) — no new
// intent, permission, or business action is introduced here.
export function VoiceHelp() {
  const [open, setOpen] = React.useState(false);
  const role = useAuthStore((s) => s.user?.role);
  const intents = getAvailableVoiceIntents(role);

  return (
    <div className="border-t border-accent/20 pt-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between text-xs font-semibold uppercase tracking-wide text-muted-foreground"
        aria-expanded={open}
      >
        <span>What can I say? ({intents.length})</span>
        {open ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
      </button>

      {open && (
        <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto pr-1">
          {intents.map((intent) => (
            <li key={intent.id} className="text-xs text-muted-foreground">
              <span className="italic text-foreground">&ldquo;{intent.triggers[0]}&rdquo;</span> — {intent.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
