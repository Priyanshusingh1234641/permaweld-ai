"use client";
import { useQuery } from "@tanstack/react-query";
import { getAiFeedbackList } from "@/lib/api/ai-chat";

// MASTER TASK v3, Item 9 (2026-11-10) — the MD-only 👍/👎 review list.
export function useAiFeedbackList(limit = 50) {
  return useQuery({ queryKey: ["ai-feedback-list", limit], queryFn: () => getAiFeedbackList(limit) });
}
