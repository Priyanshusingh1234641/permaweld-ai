// MASTER TASK v4, Phase 6 — WhatsApp Cloud API. Mirrors
// agent_core/whatsapp_cloud/* + fastapi_service/services/
// whatsapp_cloud_service.py exactly.

export interface WhatsAppCloudStatus {
  whatsapp_enabled: boolean;
  kill_switch_active: boolean;
  configured: {
    access_token: boolean;
    phone_number_id: boolean;
    app_secret: boolean;
    verify_token: boolean;
    business_account_id: boolean;
  };
  approved_templates: string[];
}

export type WhatsAppOutboundDraftStatus = "draft" | "approved" | "rejected";

export interface WhatsAppOutboundDraft {
  draft_id: string;
  status: WhatsAppOutboundDraftStatus;
  created_at: string;
  created_by: string;
  template_name: string;
  to_number: string;
  params: Record<string, string>;
  decided_at: string | null;
  decided_by: string | null;
  send_result: { status: string; reason?: string; outbox_id?: string } | null;
}

export interface WhatsAppInboundMessage {
  message_id: string;
  from_number: string;
  message_type: string;
  text: string | null;
  media_id: string | null;
  received_at: string;
  routed_to: string | null;
  routed_result: unknown;
}
