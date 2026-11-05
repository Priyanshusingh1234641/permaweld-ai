"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getBusinessReportDigestPreview, getTestOutbox, queueBusinessReportTestSend } from "@/lib/api/business-report-digest";

// MASTER TASK v3, Part 6 — Daily Business Report digest preview + the
// shared TEST MODE outbox viewer (also used by Part 4's stock alerts and
// Part 8's collections/tender drafts).
export function useBusinessReportDigestPreview() {
  return useQuery({ queryKey: ["business-report-digest-preview"], queryFn: getBusinessReportDigestPreview, staleTime: 5 * 60_000 });
}

export function useQueueBusinessReportTestSendMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: queueBusinessReportTestSend,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["test-outbox"] });
    },
  });
}

export function useTestOutbox(params?: { channel?: "email" | "whatsapp" | "sms"; limit?: number }) {
  return useQuery({
    queryKey: ["test-outbox", params?.channel ?? "all", params?.limit ?? 50],
    queryFn: () => getTestOutbox(params),
    staleTime: 30_000,
  });
}
