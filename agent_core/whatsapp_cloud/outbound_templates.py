"""WhatsApp Cloud API — approved outbound templates, MASTER TASK v4,
Phase 6.

"Outbound via approved templates only, through approvals + kill
switch." Three real constraints enforced together, every time:
  1. Only a template from this small, explicit registry can ever be
     sent — never arbitrary free text (Meta's own Cloud API requires
     pre-approved templates for business-initiated conversations
     anyway; this registry mirrors that discipline at our own layer).
  2. A human must approve the specific (template, recipient, params)
     combination first (see outbound_draft_store.py).
  3. Even after approval, the actual send is gated by BOTH
     WHATSAPP_ENABLED (this phase's own flag, default/always false
     today) and the existing automation kill switch — either blocks it,
     and it is recorded to the local TEST MODE outbox instead, the same
     structural guarantee every other outbound path in this app has.
"""
from __future__ import annotations

import os
from typing import Any

# A deliberately small, explicit set — adding a new one is a code
# change, never a runtime-configurable string, so "approved templates
# only" cannot be bypassed by passing an arbitrary template name.
APPROVED_TEMPLATES: dict[str, str] = {
    "payment_reminder": "Hi {client_name}, a payment of Rs {amount} is currently outstanding with us. Kindly arrange payment at the earliest. - Permaweld",
    "quotation_ready": "Hi {client_name}, your quotation {quote_no} is ready. Please check your email or contact us for details. - Permaweld",
    "rfq_acknowledgement": "Hi, we've received your enquiry and will send a quotation shortly. - Permaweld",
}


def is_whatsapp_enabled() -> bool:
    return os.getenv("WHATSAPP_ENABLED", "false").strip().lower() == "true"


def render_template(template_name: str, params: dict[str, Any]) -> str:
    if template_name not in APPROVED_TEMPLATES:
        raise ValueError(f"{template_name!r} is not an approved template")
    try:
        return APPROVED_TEMPLATES[template_name].format(**params)
    except KeyError as exc:
        raise ValueError(f"template {template_name!r} is missing a required parameter: {exc}") from exc


def send_approved_template(template_name: str, to_number: str, params: dict[str, Any], approved_by: str) -> dict[str, Any]:
    """The one real send entry point. Always checked, in this order:
    kill switch, then WHATSAPP_ENABLED — either blocks the real send
    and this records a TEST MODE outbox entry instead, same as every
    other outbound path."""
    body = render_template(template_name, params)

    from agent_core.operations.kill_switch import get_kill_switch

    if get_kill_switch().is_active:
        return _blocked(to_number, body, template_name, "Automation kill switch is active.")
    if not is_whatsapp_enabled():
        return _blocked(to_number, body, template_name, "WHATSAPP_ENABLED is not true.")

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(to_number):
        return _blocked(to_number, body, template_name, "blocked: not in allowlist")

    return _send_via_meta_cloud_api(to_number, body, template_name, approved_by)


def _blocked(to_number: str, body: str, template_name: str, reason: str) -> dict[str, Any]:
    from agent_core.notifications.test_mode_outbox import send_test_mode

    outbox_record = send_test_mode(channel="whatsapp", to=[to_number], subject=None, body=body, source="whatsapp_cloud_api", reason=reason)
    return {"status": "blocked", "reason": reason, "template": template_name, "outbox_id": outbox_record["id"]}


def _send_via_meta_cloud_api(to_number: str, body: str, template_name: str, approved_by: str) -> dict[str, Any]:
    """The real Meta Cloud API send call — built for completeness, but
    structurally unreachable while either gate above is active (which
    is always, today). Never exercised by any test with a real network
    call."""
    import requests

    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not access_token or not phone_number_id:
        return {"status": "error", "reason": "WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID is not configured", "template": template_name}

    from agent_core.whatsapp_cloud.media import GRAPH_API_VERSION

    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{phone_number_id}/messages"
    resp = requests.post(
        url,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        json={"messaging_product": "whatsapp", "to": to_number, "type": "text", "text": {"body": body}},
        timeout=20,
    )
    resp.raise_for_status()
    return {"status": "sent", "template": template_name, "approved_by": approved_by, "meta_response": resp.json()}
