"use client";
import { AgentChat } from "@/components/shared/agent-chat";
import { useTallyQuickQuestions } from "@/hooks/use-tally";

// Port of web/src/pages/Tally.tsx's AIChatTab — reuses Batch 1's shared
// AgentChat component pointed at POST /api/tally/ask (same
// {query, history} -> {answer} shape it was generalized from), with the
// real quick-question chips from GET /api/tally/quick-questions.
export function TallyAiChatTab() {
  const { data } = useTallyQuickQuestions();

  return (
    <AgentChat
      endpoint="/api/tally/ask"
      bodyKey="query"
      placeholder="Ask about Tally sales, stock, purchases…"
      suggestions={data?.questions}
    />
  );
}
