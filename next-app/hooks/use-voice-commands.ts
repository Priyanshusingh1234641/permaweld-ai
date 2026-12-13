"use client";
import * as React from "react";
import { useRouter, usePathname } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore, type VoiceLanguageMode } from "@/stores/voice-store";
import { useVoiceRecognition, type RecognitionStatus } from "./use-voice-recognition";
import { useSpeechSynthesis } from "./use-speech-synthesis";
import { useVoicePreferences } from "./use-voice-preferences";
import { matchIntent } from "@/lib/voice/command-matcher";
import { classifyQuestionShape } from "@/lib/voice/question-router";
import { checkVoicePermission } from "@/lib/voice/voice-permissions";
import { buildNavigationHref, isValidUiAction } from "@/lib/actions/action-registry";
import { normalizeScreenContext } from "@/lib/screen-context";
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
import { askBusinessAiStream } from "@/lib/api/ai-chat-stream";
import { toSpokenText, sanitizeSpeechText, detectSpokenLanguage, isLikelyOwnVoiceEcho, shouldInterruptOnInterimSpeech } from "@/lib/voice/speech-utils";
import type { Role } from "@/types/auth";
import type { AiChatResult } from "@/types/ai-chat";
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
  const pathname = usePathname();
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
  // Voice Phase 4 (master task Part 7) — the live, progressively-
  // growing DISPLAY text of the current in-flight streamed turn (Voice
  // Phase 2's display_delta events), so the UI can show the answer
  // typing in as it streams instead of only the ack text + a typing-
  // dots placeholder until the whole answer is ready. null = no
  // streamed turn is currently in flight (either nothing is happening,
  // or the turn already finished and finish()'s own lastResult is now
  // authoritative) — distinct from "" (a turn has started streaming but
  // no DISPLAY text has arrived yet), so the UI can keep showing the
  // typing-dots placeholder for that brief gap instead of an empty
  // bubble.
  const [liveDisplayText, setLiveDisplayText] = React.useState<string | null>(null);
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
  // Global JARVIS-style assistant — root-cause investigation into "voice
  // commands not producing a spoken response". Holds the exact text most
  // recently HANDED to synthesis.speak() (never the displayed
  // responseText — that can differ after toSpokenText()'s ₹/%/&
  // conversions), so handleTranscript below can tell a genuine new
  // command apart from the mic picking up the assistant's own voice
  // while it's still talking (continuous mode deliberately keeps the mic
  // live during "speaking" for barge-in — see Phase 62 — but the Web
  // Speech API has no echo cancellation for that path). See
  // lib/voice/speech-utils.ts::isLikelyOwnVoiceEcho for the heuristic.
  const lastSpokenTextRef = React.useRef<string | null>(null);
  // ChatGPT-voice-like responsiveness phase — a monotonically-increasing
  // "whose turn is this" counter. Each handleTranscript call claims the
  // next id at the moment it actually starts processing; after either of
  // the two async calls below (askBusinessAi / fetchAndBuildQueryResponse)
  // resolves, the result is only applied if no NEWER turn has started in
  // the meantime — otherwise it is a stale answer to a question that is
  // no longer the current one and is silently dropped (never shown,
  // never spoken, never added to history). Guards against a slow turn's
  // response landing after a faster, later turn has already answered.
  const turnIdRef = React.useRef(0);
  // ChatGPT-voice-like responsiveness phase — lightweight, dev-console-only
  // latency instrumentation (no business data, just timestamps) so actual
  // bottlenecks can be measured instead of guessed. See this phase's
  // report for real numbers captured with this exact logging.
  const turnStartedAtRef = React.useRef<number>(0);
  // Voice Phase 2 (streaming) — the in-flight streamed request's own
  // AbortController, if any. A newer turn starting (barge-in or a fresh
  // transcript) aborts the previous turn's stream outright, rather than
  // just letting its events arrive and be silently dropped by the
  // existing turnIdRef staleness check below — this stops the backend
  // from continuing to run a Claude call (and keep incurring real token
  // cost) for an answer nobody is listening for anymore.
  const activeStreamAbortRef = React.useRef<AbortController | null>(null);

  const finish = React.useCallback(
    (visualState: VoiceRecognitionState, result: VoiceCommandResult, opts?: { speechAlreadyStreamed?: boolean }) => {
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
      //
      // Voice Phase 2 (streaming) — `opts.speechAlreadyStreamed` is true
      // only for an "answered" turn whose speech was already spoken live,
      // sentence-by-sentence, as it streamed in (English voice turns —
      // see handleTranscript's streaming branch and
      // agent_core/llm/service.py's _StreamSplitter for why only English
      // qualifies). Calling synthesis.speak() again here on the SAME full
      // text would cancel that in-progress sentence queue and restart
      // speaking the whole answer from the beginning — exactly the
      // double-speak this flag exists to prevent.
      if (voiceResponseEnabled && !opts?.speechAlreadyStreamed) {
        const speechText = result.aiChatResult?.speech_text;
        const spokenText = speechText ? sanitizeSpeechText(speechText) : toSpokenText(result.responseText);
        lastSpokenTextRef.current = spokenText;
        const requestedSpeakAt = typeof performance !== "undefined" ? performance.now() : 0;
        console.debug("[voice:latency] response ready -> requesting speech", { msSinceTurnStart: Math.round(requestedSpeakAt - turnStartedAtRef.current) });
        synthesis.speak(spokenText);
      } else if (opts?.speechAlreadyStreamed) {
        // Still record what was actually spoken, for isLikelyOwnVoiceEcho's
        // own barge-in-vs-echo heuristic above — the streamed sentences
        // were already individually sanitized/redacted/grouped
        // server-side (agent_core/llm/service.py's _StreamSplitter), so
        // the concatenation of what was queued is the real spoken text.
        const speechText = result.aiChatResult?.speech_text;
        if (speechText) lastSpokenTextRef.current = sanitizeSpeechText(speechText);
      }
    },
    [addHistoryEntry, synthesis, voiceResponseEnabled]
  );

  const handleTranscript = React.useCallback(
    async (transcript: string) => {
      // Global JARVIS-style assistant — discard a transcript that is very
      // likely the mic hearing the assistant's OWN in-progress answer,
      // not a real new command. Must run BEFORE the barge-in cancel()
      // below: a genuine echo must never cut off the real answer that is
      // still playing. A real interruption (even a short one, "stop",
      // "wait") is never discarded — see the heuristic's own length/
      // substring guards.
      if (synthesis.isSpeaking && isLikelyOwnVoiceEcho(transcript, lastSpokenTextRef.current)) {
        return;
      }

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
      // Voice Phase 2 (streaming) — see activeStreamAbortRef's own
      // comment: a brand-new transcript always supersedes whatever
      // streamed request (if any) was still in flight for the previous
      // turn.
      activeStreamAbortRef.current?.abort();
      const myTurnId = ++turnIdRef.current;
      turnStartedAtRef.current = typeof performance !== "undefined" ? performance.now() : 0;
      setCommandPhase("processing");
      const match = matchIntent(transcript);

      // PermaBot analyst mode, 2026-12-13 — THE VOICE BUG FIX. See
      // lib/voice/question-router.ts for the full root-cause write-up.
      // In short: the intent trigger lists contain bare single words
      // ("sales", "stock", "reports"), so a real question that merely
      // CONTAINS one of them ("why did sales drop compared to last
      // year?") matched a navigation intent and was answered with
      // "Opening Sales..." instead of ever reaching PermaBot — which is
      // precisely why the same question typed into the text panel, whose
      // path has no matcher in it at all, always worked.
      //
      // A question-shaped transcript is therefore treated as unknown
      // from here on, so it takes the SAME Claude path a typed question
      // takes. Deliberately placed AFTER matchIntent so a `blocked`
      // intent (the safety layer) is still resolved first below and can
      // never be reinterpreted as a question.
      const questionShape = classifyQuestionShape(transcript);
      // A `blocked` intent is the safety layer and always wins. Checked
      // across BOTH shapes a match can carry it in: `intent` for a
      // single match, and `candidates` for an ambiguous one — matchIntent
      // resolves blocked intents in their own pass first and can return
      // an ambiguous result made entirely of blocked candidates, which
      // an `intent`-only check would have let through to PermaBot.
      const matchedBlocked =
        match.intent?.kind === "blocked" || (match.candidates ?? []).some((candidate) => candidate.kind === "blocked");
      const routeToAssistant = match.status === "unknown" || (!matchedBlocked && questionShape.isQuestion);
      if (routeToAssistant && match.status !== "unknown") {
        console.debug("[voice:routing] question-shaped — sending to PermaBot instead of intent", {
          matchedIntent: match.status === "matched" ? match.intent?.id : match.status,
          signals: questionShape.signals,
        });
      }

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
      if (routeToAssistant) {
        try {
          // Phase 63 — the same conversational-context parameter the text
          // panel now sends, sourced from this session's own voiceStore
          // history so a spoken follow-up ("and for last month?") can
          // resolve naturally too. Phase 83B's structured conversation
          // context (agent_core/llm/conversation_context.py) already
          // resolves "its"/"that customer" server-side keyed by this
          // SAME conversationIdRef — nothing new to thread through here.
          // Phase 90 — the current route, normalized against the known-
          // page whitelist (lib/screen-context.ts), same as the text panel.
          const resolvedVoiceLanguage = resolveVoiceLanguage(voiceLanguageMode, transcript);

          // Master task Part 1 item 3 — speak a short, immediate
          // acknowledgement the instant this transcript is routed to
          // Claude, so the user hears SOMETHING well under a second in,
          // rather than silence for however long the real answer takes.
          // Browser TTS only (no backend round-trip for this). The real
          // answer's later synthesis.speak() call (in finish(), or the
          // one right below if it arrives before this utterance finishes)
          // already cancels any in-progress utterance first (see
          // use-speech-synthesis.ts's speak()), so this can never overlap
          // with or delay the real answer — it simply fills the gap.
          if (voiceResponseEnabled) {
            const ackText = resolvedVoiceLanguage === "hindi" || resolvedVoiceLanguage === "hinglish" ? "Ek second, check kar raha hoon." : "One moment, checking.";
            synthesis.speak(ackText);
          }

          const requestSentAt = typeof performance !== "undefined" ? performance.now() : 0;
          // Voice Phase 4 — "" (not null) the instant streaming starts,
          // so the UI can switch from the typing-dots placeholder to a
          // (currently empty) live bubble right away; the first
          // display_delta event below fills it in.
          setLiveDisplayText("");

          // Voice Phase 2 (streaming) — the same endpoint the text panel
          // would hit via askBusinessAi(), but consumed as a live SSE
          // stream so the first spoken sentence can play well before the
          // full answer has finished generating (see
          // agent_core/llm/service.py's ask_business_question_stream()
          // and reference/GENERATIVE_VOICE_PLAN.md §5).
          const abortController = new AbortController();
          activeStreamAbortRef.current = abortController;
          let firstChunkAt: number | null = null;
          let firstSpeechQueuedAt: number | null = null;
          let sentencesStreamed = 0;
          let result: AiChatResult | null = null;

          let events: Awaited<ReturnType<typeof askBusinessAiStream>> | null = null;
          try {
            events = await askBusinessAiStream({
              message: transcript,
              history: buildVoiceHistory(voiceHistory),
              conversationId: conversationIdRef.current,
              currentScreen: normalizeScreenContext(pathname),
              voiceLanguage: resolvedVoiceLanguage,
              signal: abortController.signal,
            });
          } catch {
            // Opening the stream itself failed (network error, a 403/429
            // from the same pre-flight gates ai_chat_stream() applies,
            // etc.) — fall back to the existing one-shot, non-streaming
            // call rather than surfacing an error for what may be a
            // transient streaming-specific problem. No sentence has been
            // queued yet at this point, so there is nothing to undo.
            if (myTurnId === turnIdRef.current) {
              result = await askBusinessAi(transcript, "voice", buildVoiceHistory(voiceHistory), conversationIdRef.current, normalizeScreenContext(pathname), resolvedVoiceLanguage);
            }
          }

          if (events) {
            for await (const event of events) {
              if (myTurnId !== turnIdRef.current) break; // a newer turn has already taken over — stop acting on this one
              if (firstChunkAt === null) {
                firstChunkAt = typeof performance !== "undefined" ? performance.now() : 0;
                console.debug("[voice:latency] first stream chunk received", { msSinceRequestSent: Math.round(firstChunkAt - requestSentAt) });
              }
              if (event.type === "display_delta") {
                setLiveDisplayText((prev) => (prev ?? "") + event.text);
              } else if (event.type === "speech_sentence") {
                if (voiceResponseEnabled) {
                  sentencesStreamed += 1;
                  if (firstSpeechQueuedAt === null) {
                    firstSpeechQueuedAt = typeof performance !== "undefined" ? performance.now() : 0;
                    console.debug("[voice:latency] first TTS audio actually playing", { msSinceTurnStart: Math.round(firstSpeechQueuedAt - turnStartedAtRef.current) });
                  }
                  synthesis.enqueue(event.text);
                }
              } else if (event.type === "done") {
                // `result` must be byte-shaped like AiChatResult (what
                // every other finish() caller already passes as
                // aiChatResult) — built explicitly here rather than via
                // the event object directly, since that carries an extra
                // SSE-only "type" discriminant AiChatResult does not have.
                result = {
                  answer: event.answer,
                  status: event.status,
                  tool_calls: event.tool_calls,
                  model: event.model,
                  input_tokens: event.input_tokens,
                  output_tokens: event.output_tokens,
                  duration_ms: event.duration_ms,
                  request_id: event.request_id,
                  ui_actions: event.ui_actions,
                  // PermaBot analyst mode, 2026-12-13 — carried through
                  // from the stream's own "done" event, same as every
                  // other field here, so a spoken answer's chart renders
                  // in voice-transcript.tsx exactly as it does in the
                  // text panel.
                  charts: event.charts,
                  active_context: event.active_context,
                  speech_text: event.speech_text,
                };
              }
            }
          }
          if (myTurnId !== turnIdRef.current) return;
          if (!result) {
            // The stream ended (aborted, or the connection dropped)
            // without ever delivering a "done" event — the same
            // "unavailable" degradation a network failure on the
            // non-streaming endpoint would already produce.
            throw new Error("voice stream ended without a result");
          }

          const responseReceivedAt = typeof performance !== "undefined" ? performance.now() : 0;
          console.debug("[voice:latency] AI-routed turn (streamed)", {
            msRecognitionToRequest: Math.round(requestSentAt - turnStartedAtRef.current),
            msRequestRoundTrip: Math.round(responseReceivedAt - requestSentAt),
            backendReportedMs: result.duration_ms,
            sentencesStreamedLive: sentencesStreamed,
          });

          // Phase 84A — voice-driven navigation. Reuses the EXISTING
          // 3-gate Action Registry unchanged: isValidUiAction() (the same
          // independent frontend gate business-ai-chat-panel.tsx already
          // uses) then buildNavigationHref(), which already returns null
          // for every GENERATE_*_PDF type (a browser download needs a
          // real user gesture, never auto-triggered) and for any action
          // whose risk_level isn't READ_ONLY — so this can only ever
          // auto-navigate to an existing, already-RBAC-checked, read-only
          // page. Never a write action: control_automation/
          // record_payment_received never attach a ui_action at all (see
          // tests/test_phase84a_voice_navigation.ts's own regression
          // guard). Only the FIRST navigable action auto-opens, exactly
          // mirroring the deterministic query intents below (one
          // destination per turn) — every action still renders its own
          // tappable card too (voice-transcript.tsx, unchanged), so a
          // second/later action in the same turn remains reachable.
          const navigableAction = (result.ui_actions ?? [])
            .filter(isValidUiAction)
            .map((action) => buildNavigationHref(action))
            .find((href): href is string => href !== null);
          if (navigableAction) router.push(navigableAction);

          // Voice Phase 4 — the live bubble's job is done; finish()
          // below records the real, final responseText into history,
          // which the normal (non-live) rendering path already shows.
          setLiveDisplayText(null);

          finish("success", {
            transcript,
            recognized: true,
            matchedIntentId: null,
            targetRoute: navigableAction ?? null,
            permission: null,
            executionKind: "answered",
            // result.answer is already an honest, safe string for every
            // status (ok/limited/unavailable/invalid_request) — see
            // agent_core/llm/service.py's _unavailable_result()/ChatResult
            // — so no per-status branching is needed here.
            responseText: result.answer,
            aiChatResult: result,
          }, { speechAlreadyStreamed: sentencesStreamed > 0 });
        } catch {
          if (myTurnId !== turnIdRef.current) return; // a newer turn has already taken over — don't surface a stale error either
          setLiveDisplayText(null);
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
        const requestSentAt = typeof performance !== "undefined" ? performance.now() : 0;
        const responseText = await fetchAndBuildQueryResponse(intent.id, queryClient, role, followUpContextRef);
        console.debug("[voice:latency] deterministic-intent turn", {
          msRecognitionToRequest: Math.round(requestSentAt - turnStartedAtRef.current),
          msRequest: Math.round((typeof performance !== "undefined" ? performance.now() : 0) - requestSentAt),
        });
        if (myTurnId !== turnIdRef.current) return; // a newer turn has already taken over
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
        if (myTurnId !== turnIdRef.current) return;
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
    [finish, queryClient, router, pathname, role, synthesis, voiceHistory, voiceLanguageMode, voiceResponseEnabled]
  );

  // ChatGPT-voice-like responsiveness phase — the actual "immediate
  // interruption" behavior (requirement 1). Fires on every INTERIM
  // result (use-voice-recognition.ts now always requests them), as soon
  // as the engine has any real guess at what's being said — never
  // waiting for the full sentence or a final result. Only ever CANCELS
  // the in-progress utterance; it never executes anything as a command
  // (that still only ever happens from handleTranscript above, on a
  // real final result) and never duplicates the final-result echo guard
  // there — this is a SEPARATE, more conservative check tuned for short,
  // still-growing fragments (see shouldInterruptOnInterimSpeech's own
  // header comment for why the two can't share one threshold).
  const handleInterimResult = React.useCallback(
    (interimTranscript: string) => {
      if (!synthesis.isSpeaking) return;
      if (!shouldInterruptOnInterimSpeech(interimTranscript, lastSpokenTextRef.current)) return;
      synthesis.cancel();
    },
    [synthesis]
  );

  // JARVIS Phase A — the command/conversation recognition session (NOT
  // the wake-word listener, which deliberately stays English-only; see
  // use-wake-word.ts) now listens in whichever language the user has
  // chosen (use-voice-preferences.ts), defaulting to the same "en-IN"
  // every existing user already has.
  const recognition = useVoiceRecognition(handleTranscript, handleInterimResult, recognitionLanguage);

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
    // Voice Phase 4 (master task Part 7) — see each field's own
    // declaration/comment above for the full reasoning.
    liveDisplayText,
    ttsFallbackNotice: synthesis.ttsFallbackNotice,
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
