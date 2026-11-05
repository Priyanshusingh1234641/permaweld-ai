import { apiGet, apiPost } from "./client";
import type { BusinessReportDigest, OutboxListResponse, QueueTestSendResult } from "@/types/business-report-digest";

// MASTER TASK v3, Part 6 — md-only. /queue-test-send only ever queues a
// TEST MODE outbox record — no real send path exists behind it.
export function getBusinessReportDigestPreview() {
  return apiGet<BusinessReportDigest>("/api/business-report-digest/preview");
}

export function queueBusinessReportTestSend() {
  return apiPost<QueueTestSendResult>("/api/business-report-digest/queue-test-send");
}

export function getTestOutbox(params?: { channel?: "email" | "whatsapp" | "sms"; limit?: number }) {
  const search = new URLSearchParams();
  if (params?.channel) search.set("channel", params.channel);
  if (params?.limit) search.set("limit", String(params.limit));
  const qs = search.toString();
  return apiGet<OutboxListResponse>(`/api/test-outbox/list${qs ? `?${qs}` : ""}`);
}
