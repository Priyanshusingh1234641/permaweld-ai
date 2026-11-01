"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore, type VoiceLanguageMode } from "@/stores/voice-store";
import { useVoiceRecognition, type RecognitionStatus } from "./use-voice-recognition";
import { useSpeechSynthesis } from "./use-speech-synthesis";
import { useVoicePreferences } from "./use-voice-preferences";
import { matchIntent } from "@/lib/voice/command-matcher";
import { checkVoicePermission } from "@/lib/voice/voice-permissions";
import {
  buildDailySummaryResponse,
  buildFastMovingResponse,
  buildFollowUpPriorityResponse,
  buildNoMovementResponse,
  buildOutstandingResponse,
  buildQuotationIntelligenceResponse,
  buildSalesResponse,
  buildStockResponse,
  buildWhyPriorityResponse,
  type FollowUpPriorityContext,
} from "@/lib/voice/query-responses";
import { buildAlertCenterSpokenSummary, buildUnifiedAlerts } from "@/lib/domain/alert-center";
import { buildAlertHistorySpokenSummary } from "@/lib/domain/alert-lifecycle";
import { ACCOUNTS_ROLES, STOCK_ROLES, QUOTATION_ROLES } from "@/lib/domain/roles";
import { getOutstandingIntelligence } from "@/lib/api/outstanding-intelligence";
import type { MutableRefObject } from "react";
import { getStockIntelligence } from "@/lib/api/stock-intelligence";
import { getDailySummary } from "@/lib/api/daily-intelligence";
import { getQuotationIntelligenceSummary } from "@/lib/api/quotation";
import { getAutomationStatus } from "@/lib/api/automation";
import { listApprovals } from "@/lib/api/approvals";
import { getAlertHistory } from "@/lib/api/alert-history";
import { askBusinessAi } from "@/lib/api/ai-chat";
import { toSpokenText, sanitizeSpeechText, detectSpokenLanguage } from "@/lib/voice/speech-utils";
import type { Role } from "@/types/auth";
import type { VoiceCommandResult, VoiceHistoryEntry, VoiceRecognitionState } from "@/types/voice";

// Smart Features Phase 6 — orchestrates recognition → deterministic intent
// match → role permission check → execution (navigate, and for query
// intents, fetch REAL data from an existing Phase 1/3/4/5 endpoint,
// speak/display a concise summary, then navigate). No LLM anywhere in this
// pipeline. No intent here ever calls a write endpoint, the Approval
// Engine, the Kill Switch, or the Safe Action Framework — every query
// intent's fetcher below is a plain GET through an already-existing,
// already-authoritative API function.
//
// Query fetches go through the SAME TanStack Query cache keys the
// corresponding pages' own hooks already use (see the queryKey values
// below, matching hooks/use-outstanding-intelligence.ts,
// hooks/use-stock-intelligence.ts, hooks/use-daily-intelligence.ts, and
// hooks/use-quotation.ts exactly) — so navigating to the target page
// immediately afterward reuses the same warm cache instead of a second
// redundant fetch.
// Pure mapping, no side effects — used to derive the displayed state
// directly from useVoiceRecognition's own status on every render, instead
// of copying it into a second piece of state via an effect.
function recognitionStatusToVoiceState(status: RecognitionStatus): VoiceRecognitionState {
  switch (status) {
    case "listening":
      return "listening";
    case "unsupported":
      return "unsupported";
    case "mic-permission-denied":
      return "mic-permission-denied";
    case "empty":
      return "empty";
    case "error":
      return "error";
    case "result":
      return "processing"; // transient — handleTranscript sets commandPhase immediately after
    case "idle":
    default:
      return "idle";
  }
}

// Smart Features Phase 7/8 — "Show critical issues" fetches ONLY the
// categories the current user's own real role already has backend
// permission for (mirroring app/(dashboard)/alert-center/page.tsx's
// identical gating, never a new permission concept) so voice can never
// expose a category a click-through wouldn't have shown either. Phase 8
// adds "sales" to this set, gated md-only exactly like automation/
// data_quality (sales alerts are sourced from the md-only daily-summary
// endpoint — see SALES_ALERT_RULES.md).
async function fetchCriticalIssuesResponse(role: Role | undefined, queryClient: ReturnType<typeof useQueryClient>): Promise<string> {
  const canSeeOutstanding = Boolean(role && ACCOUNTS_ROLES.includes(role));
  const canSeeStock = Boolean(role && STOCK_ROLES.includes(role));
  const canSeeQuotation = Boolean(role && QUOTATION_ROLES.includes(role));
  const canSeeAutomation = role === "md";
  const canSeeSales = role === "md";

  const [outstandingData, stockData, quotationData, automationData, approvalsData, summaryData] = await Promise.all([
    canSeeOutstanding ? queryClient.fetchQuery({ queryKey: ["outstanding-intelligence"], queryFn: getOutstandingIntelligence }) : Promise.resolve(undefined),
    canSeeStock ? queryClient.fetchQuery({ queryKey: ["stock-intelligence"], queryFn: getStockIntelligence }) : Promise.resolve(undefined),
    canSeeQuotation ? queryClient.fetchQuery({ queryKey: ["quotation-intelligence-summary"], queryFn: getQuotationIntelligenceSummary }) : Promise.resolve(undefined),
    canSeeAutomation ? queryClient.fetchQuery({ queryKey: ["automation-status"], queryFn: getAutomationStatus }) : Promise.resolve(undefined),
    canSeeAutomation ? queryClient.fetchQuery({ queryKey: ["approvals", "all"], queryFn: () => listApprovals(undefined) }) : Promise.resolve(undefined),
    canSeeSales ? queryClient.fetchQuery({ queryKey: ["daily-summary"], queryFn: getDailySummary }) : Promise.resolve(undefined),
  ]);

  const alerts = buildUnifiedAlerts({
    outstanding: outstandingData?.alerts,
    stock: stockData?.alerts,
    quotation: quotationData,
    automation: automationData,
    approvals: approvalsData?.approvals,
    sales: summaryData ? { result: summaryData.sales, generatedAt: summaryData.generated_at } : undefined,
  });
  return buildAlertCenterSpokenSummary(alerts);
}

async function fetchAndBuildQueryResponse(
  intentId: string,
  queryClient: ReturnType<typeof useQueryClient>,
  role: Role | undefined,
  followUpContextRef: MutableRefObject<FollowUpPriorityContext | null>
): Promise<string> {
  switch (intentId) {
    case "outstanding": {
      const data = await queryClient.fetchQuery({ queryKey: ["outstanding-intelligence"], queryFn: getOutstandingIntelligence });
      return buildOutstandingResponse(data);
    }
    case "stock": {
      const data = await queryClient.fetchQuery({ queryKey: ["stock-intelligence"], queryFn: getStockIntelligence });
      return buildStockResponse(data);
    }
    case "fast_moving_products": {
      const data = await queryClient.fetchQuery({ queryKey: ["stock-intelligence"], queryFn: getStockIntelligence });
      return buildFastMovingResponse(data);
    }
    case "no_movement_products": {
      const data = await queryClient.fetchQuery({ queryKey: ["stock-intelligence"], queryFn: getStockIntelligence });
      return buildNoMovementResponse(data);
    }
    case "follow_up_priority": {
      const data = await queryClient.fetchQuery({ queryKey: ["outstanding-intelligence"], queryFn: getOutstandingIntelligence });
      const { text, context } = buildFollowUpPriorityResponse(data);
      followUpContextRef.current = context;
      return text;
    }
    // Voice Follow-Up Rule: no fetch here at all — answers ONLY from the
    // context the most recent follow_up_priority query already produced.
    case "why_priority":
      return buildWhyPriorityResponse(followUpContextRef.current);
    case "daily_summary": {
      const data = await queryClient.fetchQuery({ queryKey: ["daily-summary"], queryFn: getDailySummary });
      return buildDailySummaryResponse(data);
    }
    case "quotation_intelligence": {
      const data = await queryClient.fetchQuery({ queryKey: ["quotation-intelligence-summary"], queryFn: getQuotationIntelligenceSummary });
      return buildQuotationIntelligenceResponse(data);
    }
    case "critical_issues":
      return fetchCriticalIssuesResponse(role, queryClient);
    case "sales_summary": {
      const data = await queryClient.fetchQuery({ queryKey: ["daily-summary"], queryFn: getDailySummary });
      return buildSalesResponse(data.sales);
    }
    case "alert_history": {
      const data = await queryClient.fetchQuery({ queryKey: ["alert-history"], queryFn: getAlertHistory });
      return buildAlertHistorySpokenSummary(data);
    }
    default:
      return "That information is not available.";
  }
}

// Phase 63 — maps the existing, ephemeral voiceStore history (newest
// first, ALL command kinds) into the last few {role, content} pairs the
// backend's conversational-context parameter expects, oldest first — the
// exact same shape/purpose as BusinessAiChatPanel's own buildHistory(),
// just sourced from voiceStore instead of local component state, since
// voice has no separate "turns" state of its own to reuse. No new
// storage: voiceStore.history already exists (Phase 6), unchanged here.
const MAX_VOICE_HISTORY_TURNS = 5;

function buildVoiceHistory(history: VoiceHistoryEntry[]): { role: "user" | "assistant"; content: string }[] {
  return history
    .filter((h) => h.transcript.trim() && h.resultSummary.trim())
    .slice(0, MAX_VOICE_HISTORY_TURNS)
    .reverse()
    .flatMap((h) => [
      { role: "user" as const, content: h.transcript },
      { role: "assistant" as const, content: h.resultSummary },
    ]);
}

// Generative JARVIS Voice — plan §3. Resolves the user's chosen
// VoiceLanguageMode to the literal value agent_core/llm/system_prompt.py
// expects ("english"/"hindi"/"hinglish") — "auto" is never sent as-is,
// since there is no such instruction server-side; it's resolved HERE,
// per-turn, from the just-recognized transcript, reusing the ALREADY-
// EXISTING detectSpokenLanguage() (lib/voice/speech-utils.ts) exactly as
// pickVoiceForText() already does for TTS voice selection — no new
// detection logic. A transcript captured via en-IN STT (the recommended
// locale for Auto/Hinglish, see stores/voice-store.ts) is normally plain
// Latin script even for Hinglish speech, so detectSpokenLanguage() can
// only ever distinguish "clearly Devanagari" (treated as Hindi) from
// "everything else" here — "everything else" resolves to "hinglish"
// (the more permissive mode: Claude naturally mirrors a purely-English
// question in English anyway) rather than guessing a narrower "english".
function resolveVoiceLanguage(mode: VoiceLanguageMode, transcript: string): string {
  if (mode !== "auto") return mode;
  return detectSpokenLanguage(transcript) === "hi" ? "hindi" : "hinglish";
}

export function useVoiceCommands() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const role = useAuthStore((s) => s.user?.role);
  const addHistoryEntry = useVoiceStore((s) => s.addHistoryEntry);
  const voiceHistory = useVoiceStore((s) => s.history);
  const { voiceResponseEnabled, recognitionLanguage, voiceLanguageMode } = useVoicePreferences();
  const synthesis = useSpeechSynthesis();

  // null = "let the raw recognition status drive the displayed state"
  // (idle/listening/mic-permission-denied/unsupported/empty); non-null =
  // "a transcript has been matched/processed, show this outcome instead."
  // Derived per-render below rather than synced via an effect, so setting
  // it is always a direct response to a real event (a click, a
  // recognition callback), never a same-tick setState inside a
  // useEffect body.
  const [commandPhase, setCommandPhase] = React.useState<VoiceRecognitionState | null>(null);
  const [lastResult, setLastResult] = React.useState<VoiceCommandResult | null>(null);
  // Phase 66 — one stable id for this hook instance's lifetime, so the
  // NEW opt-in persistent voice-history store (if the user has turned it
  // on in Settings) groups this session's turns together. Purely a
  // grouping key passed to askBusinessAi() below — touches nothing in the
  // existing recognition/reconnect/mute/barge-in logic in this file.
  const conversationIdRef = React.useRef(`voice_${crypto.randomUUID()}`);
  // Voice Follow-Up Rule (Phase 12, Part 9) — holds ONLY the already-fetched
  // real fields from the most recent "who should I follow up with" query, so
  // a following "why" question can explain without re-fetching or
  // fabricating. Cleared implicitly by simply never being set until that
  // query runs again — never persisted, never shared across sessions.
  const followUpContextRef = React.useRef<FollowUpPriorityContext | null>(null);

  const finish = React.useCallback(
    (visualState: VoiceRecognitionState, result: VoiceCommandResult) => {
      setLastResult(result);
      setCommandPhase(visualState);
      addHistoryEntry({
        id: typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}`,
        timestamp: new Date().toISOString(),
        transcript: result.transcript,
        resultSummary: result.responseText,
        executionKind: result.executionKind,
      });
      // Phase 52 Section 13/14 — toSpokenText() only affects what is
      // SPOKEN (₹/%/& become words a TTS engine reads naturally); the
      // displayed responseText (VoiceTranscript, history, feedback) stays
      // exactly what was produced above, unaltered.
      //
      // Generative JARVIS Voice (plan decision 2) — when this turn's
      // aiChatResult carries a real speech_text (Claude's own DISPLAY/
      // SPEECH structured response — Devanagari for Hindi, Indian
      // comma-grouped numerals, already correctly formatted), speak THAT
      // instead of re-deriving speech from responseText: speech_text is
      // only ever lightly sanitized (markdown/symbol safety net, no
      // number re-conversion — see sanitizeSpeechText()'s own comment for
      // why re-running the ₹ crore/lakh conversion over it would
      // conflict). Every other execution kind (navigated/spoke-and-
      // navigated/denied/etc.) has no aiChatResult at all and keeps using
      // toSpokenText(responseText) exactly as before — unaffected.
      if (voiceResponseEnabled) {
        const speechText = result.aiChatResult?.speech_text;
        const spokenText = speechText ? sanitizeSpeechText(speechText) : toSpokenText(result.responseText);
        synthesis.speak(spokenText);
      }
    },
    [addHistoryEntry, synthesis, voiceResponseEnabled]
  );

  const handleTranscript = React.useCallback(
    async (transcript: string) => {
      // Phase 62 (Continuous Voice Conversation) — barge-in: if a new
      // result arrives while the assistant is still speaking a previous
      // answer, stop that playback IMMEDIATELY, before any async
      // processing of the new transcript begins. Previously the old
      // utterance only stopped once a NEW answer was ready to speak
      // (synthesis.speak()'s own internal cancel()), which could be
      // several seconds later for an "answered" (Claude) turn — a real
      // latency gap this closes for both the single-shot assistant and
      // the new continuous conversation mode built on top of it.
      if (synthesis.isSpeaking) synthesis.cancel();
      setCommandPhase("processing");
      const match = matchIntent(transcript);

      // Phase 52 Section 5/6 — the existing deterministic matcher stays the
      // FIRST layer (a known command like "show outstanding" is never sent
      // to Claude); only a transcript it genuinely does not recognize
      // falls through to the SAME Claude reasoning layer the text Ask
      // Business AI panel already uses (agent_core/llm/service.py's
      // ask_business_question(), via askBusinessAi() — no second client,
      // no new permission surface: role/username are still resolved
      // server-side from the same verified JWT). Claude's own system
      // prompt (system_prompt.py) already refuses to fabricate data,
      // already asks for clarification on ambiguous/unverified customer
      // identity, and has no write-capable tool — so voice gains natural-
      // language business Q&A without gaining any new authority.
      if (match.status === "unknown") {
        try {
          // Phase 63 — the same conversational-context parameter the text
          // panel now sends, sourced from this session's own voiceStore
          // history so a spoken follow-up ("and for last month?") can
          // resolve naturally too.
          const resolvedVoiceLanguage = resolveVoiceLanguage(voiceLanguageMode, transcript);

          // Master task Part 1 item 3 — speak a short, immediate
          // acknowledgement the instant this transcript is routed to
          // Claude, so the user hears SOMETHING well under a second in,
          // rather than silence for however long the real answer takes.
          // Browser TTS only (no backend round-trip for this). The real
          // answer's later synthesis.speak() call (in finish()) already
          // cancels any in-progress utterance first (see use-speech-
          // synthesis.ts's speak()), so this can never overlap with or
          // delay the real answer — it simply fills the gap.
          if (voiceResponseEnabled) {
            const ackText = resolvedVoiceLanguage === "hindi" || resolvedVoiceLanguage === "hinglish" ? "Ek second, check kar raha hoon." : "One moment, checking.";
            synthesis.speak(ackText);
          }

          const result = await askBusinessAi(transcript, "voice", buildVoiceHistory(voiceHistory), conversationIdRef.current, resolvedVoiceLanguage);
          finish("success", {
            transcript,
            recognized: true,
            matchedIntentId: null,
            targetRoute: null,
            permission: null,
            executionKind: "answered",
            // result.answer is already an honest, safe string for every
            // status (ok/limited/unavailable/invalid_request) — see
            // agent_core/llm/service.py's _unavailable_result()/ChatResult
            // — so no per-status branching is needed here.
            responseText: result.answer,
            aiChatResult: result,
          });
        } catch {
          finish("error", {
            transcript,
            recognized: false,
            matchedIntentId: null,
            targetRoute: null,
            permission: null,
            executionKind: "error",
            responseText: "Could not reach the AI assistant right now. You can also type your question in Ask Business AI.",
          });
        }
        return;
      }

      if (match.status === "ambiguous") {
        const names = (match.candidates ?? []).map((c) => c.label).join(" or ");
        finish("ambiguous", {
          transcript,
          recognized: true,
          matchedIntentId: null,
          targetRoute: null,
          permission: null,
          executionKind: "ambiguous",
          responseText: `I found multiple possible sections: ${names}. Please specify which one you want.`,
        });
        return;
      }

      const intent = match.intent!;

      if (intent.kind === "blocked") {
        finish("blocked", {
          transcript,
          recognized: true,
          matchedIntentId: intent.id,
          targetRoute: null,
          permission: null,
          executionKind: "blocked",
          responseText: intent.blockedReason ?? "This action is not supported through voice.",
        });
        return;
      }

      const permission = checkVoicePermission(intent, role);
      if (!permission.allowed) {
        finish("permission-denied", {
          transcript,
          recognized: true,
          matchedIntentId: intent.id,
          targetRoute: intent.route ?? null,
          permission,
          executionKind: "denied",
          responseText: permission.deniedMessage ?? "You don't have permission to access this section.",
        });
        return;
      }

      if (intent.kind === "navigation") {
        if (intent.route) router.push(intent.route);
        finish("success", {
          transcript,
          recognized: true,
          matchedIntentId: intent.id,
          targetRoute: intent.route ?? null,
          permission,
          executionKind: "navigated",
          // "✅ Opening [X]" is the literal required Success-state copy (Part 1) —
          // spoken responses stay unaffected since speech doesn't render emoji.
          responseText: `✅ Opening ${intent.label}...`,
        });
        return;
      }

      // Query intent — real data only, never fabricated.
      try {
        const responseText = await fetchAndBuildQueryResponse(intent.id, queryClient, role, followUpContextRef);
        if (intent.route) router.push(intent.route);
        finish("success", {
          transcript,
          recognized: true,
          matchedIntentId: intent.id,
          targetRoute: intent.route ?? null,
          permission,
          executionKind: "spoke-and-navigated",
          responseText,
        });
      } catch {
        finish("error", {
          transcript,
          recognized: true,
          matchedIntentId: intent.id,
          targetRoute: intent.route ?? null,
          permission,
          executionKind: "error",
          responseText: "Could not retrieve that information right now.",
        });
      }
    },
    [finish, queryClient, router, role, synthesis, voiceHistory, voiceLanguageMode, voiceResponseEnabled]
  );

  // Generative JARVIS Voice — the command/conversation recognition
  // session now listens in whichever language the user has chosen
  // (use-voice-preferences.ts), defaulting to the same "en-IN" every
  // existing user already has.
  const recognition = useVoiceRecognition(handleTranscript, recognitionLanguage);

  // Derived, not synced via an effect: as soon as a transcript exists,
  // commandPhase (set by finish()/handleTranscript above) takes over from
  // the raw recognition status for everything from "processing" onward.
  // Phase 27 — while the response is actually being read aloud,
  // synthesis.isSpeaking (set only from the utterance's own onstart/onend)
  // takes precedence over whatever commandPhase already is, so the user
  // always knows the assistant is speaking rather than merely "done"; once
  // the utterance ends this falls straight back to commandPhase (e.g.
  // "success") without any extra state to manage.
  const state: VoiceRecognitionState = synthesis.isSpeaking ? "speaking" : commandPhase ?? recognitionStatusToVoiceState(recognition.status);

  const startListening = React.useCallback(() => {
    setLastResult(null);
    setCommandPhase(null); // let the live recognition status (listening/idle/…) drive the display again
    recognition.reset();
    recognition.start();
  }, [recognition]);

  const reset = React.useCallback(() => {
    setCommandPhase(null);
    setLastResult(null);
    recognition.reset();
  }, [recognition]);

  // Phase 52 Section 15/17 — "Stop Speaking" (reliable interruption) and
  // "Replay" (re-hear the same already-fetched real answer, never a new
  // fetch/call). Both operate purely on the existing synthesis hook and
  // the already-stored lastResult — neither re-asks Claude nor re-fetches
  // any data.
  const stopSpeaking = synthesis.cancel;
  const replay = React.useCallback(() => {
    if (lastResult) synthesis.speak(toSpokenText(lastResult.responseText));
  }, [lastResult, synthesis]);

  return {
    state,
    transcript: recognition.transcript,
    lastResult,
    isSupported: recognition.isSupported,
    speechSynthesisSupported: synthesis.isSupported,
    voicePreferenceLabel: synthesis.preference.label,
    isSpeaking: synthesis.isSpeaking,
    // Phase 62 (Continuous Voice Conversation) — the RAW underlying
    // SpeechRecognition status, distinct from `state` above (which
    // overlays commandPhase/isSpeaking on top of it). A continuous-mode
    // caller needs to know specifically "is the mic itself currently
    // live" to decide whether calling startListening() again would be
    // redundant (or throw, starting a second concurrent recognition
    // instance) — `state` alone can't answer that, since it reads
    // "speaking" or "processing" even while the mic is also separately
    // idle/active.
    recognitionStatus: recognition.status,
    startListening,
    stopListening: recognition.stop,
    stopSpeaking,
    replay,
    reset,
    // Dashboard 3D/motion redesign — additive passthrough of the same
    // internal function the real microphone's onresult callback already
    // calls (use-voice-recognition.ts -> here). Lets a caller feed in a
    // transcript it got some other honest way (e.g. a tapped suggestion
    // chip showing REAL, already-existing trigger text) through the
    // EXACT SAME matcher -> permission -> fetch/navigate -> finish()
    // pipeline a spoken command uses — never a second, parallel decision
    // path. Zero new logic: handleTranscript itself is completely
    // unchanged.
    handleTranscript,
  };
}
