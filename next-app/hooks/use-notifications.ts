"use client";
import { useMutation } from "@tanstack/react-query";
import { sendDailyBriefing } from "@/lib/api/notifications";

// Phase 12, Part 8. Deliberately not a query — this is a one-shot manual
// action, never polled or auto-triggered.
export function useSendDailyBriefing() {
  return useMutation({ mutationFn: sendDailyBriefing });
}
