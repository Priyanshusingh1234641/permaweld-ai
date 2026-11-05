// Mirrors fastapi_service/services/business_report_digest_service.py
// (MASTER TASK v3, Part 6).

export interface BusinessReportDigest {
  status: "OK";
  report: { generated_by: string; sections: Record<string, string[]> };
  generated_at: string;
  subject: string;
  body_text: string;
}

export interface QueueTestSendResult {
  status: "OK";
  outbox_id: string;
  queued_at: string;
}

// Mirrors agent_core/notifications/test_mode_outbox.py's own record shape.
export interface OutboxRecord {
  id: string;
  queued_at: string;
  channel: "email" | "whatsapp" | "sms";
  to: string[];
  subject: string | null;
  body: string;
  attachment_name: string | null;
  source: string;
  mode: "TEST_MODE";
}

export interface OutboxListResponse {
  status: "OK";
  records: OutboxRecord[];
}
