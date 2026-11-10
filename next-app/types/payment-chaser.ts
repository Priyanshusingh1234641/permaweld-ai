// MASTER TASK v4, Phase 2 — Payment Chaser. Mirrors
// agent_core/collection_intelligence/payment_chaser.py +
// payment_chaser_draft_store.py + fastapi_service/services/
// payment_chaser_service.py exactly.

export interface PaymentChaserMessageVariant {
  subject?: string;
  body: string;
}

export interface PaymentChaserVariants {
  en_email: PaymentChaserMessageVariant;
  en_whatsapp: PaymentChaserMessageVariant;
  hi_email: PaymentChaserMessageVariant;
  hi_whatsapp: PaymentChaserMessageVariant;
}

export interface PaymentChaser {
  client_name: string;
  risk: string;
  total_outstanding: number;
  overdue_days: number | null;
  tier: 1 | 2 | 3;
  variants: PaymentChaserVariants;
}

export type PaymentChaserDraftStatus = "draft" | "approved" | "rejected";

export interface PaymentChaserDraft {
  draft_id: string;
  status: PaymentChaserDraftStatus;
  created_at: string;
  created_by: string;
  customer_key: string | null;
  chaser: PaymentChaser;
  decided_at: string | null;
  decided_by: string | null;
  sent_channel: "email" | "whatsapp" | null;
  sent_language: "en" | "hi" | null;
  outbox_id: string | null;
}

export interface PaymentChaserSkipped {
  client_name: string;
  reason: "dispute_flagged" | "recent_receipt" | "in_cooldown" | "draft_already_pending";
}

export interface GenerateChaserDraftsResponse {
  status: string;
  created: PaymentChaserDraft[];
  skipped: PaymentChaserSkipped[];
}

export interface DisputeFlag {
  customer_key: string;
  client_name: string;
  flagged: boolean;
  reason: string;
  updated_by: string;
  updated_at: string;
}
