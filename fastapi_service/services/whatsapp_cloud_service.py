"""WhatsApp Cloud API — orchestration, MASTER TASK v4, Phase 6.

Lives in fastapi_service (not agent_core), same convention as every
other MASTER TASK v4 service. The inbound webhook endpoints themselves
have no role gate (Meta cannot present a JWT) — signature verification
IS the security boundary for those two, enforced in the router before
this service is even called. Every other function here is md-only.
"""
from __future__ import annotations

import os
from typing import Any

ALLOWED_ROLES = frozenset({"md"})


def _require_md(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def handle_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    from agent_core.whatsapp_cloud.inbound_router import process_webhook_payload

    results = process_webhook_payload(payload)
    return {"status": "ok", "results": results}


def verify_webhook_subscription(mode: str | None, token: str | None) -> str | None:
    from agent_core.whatsapp_cloud.signature import verify_subscription

    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip()
    if verify_subscription(mode, token, expected):
        return None  # caller returns the raw challenge string on success
    raise PermissionError("webhook subscription verification failed")


def get_status(role: str) -> dict[str, Any]:
    _require_md(role, "view WhatsApp Cloud API status")
    from agent_core.operations.kill_switch import get_kill_switch
    from agent_core.whatsapp_cloud.outbound_templates import APPROVED_TEMPLATES, is_whatsapp_enabled

    return {
        "whatsapp_enabled": is_whatsapp_enabled(),
        "kill_switch_active": get_kill_switch().is_active,
        "configured": {
            "access_token": bool(os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()),
            "phone_number_id": bool(os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()),
            "app_secret": bool(os.getenv("WHATSAPP_APP_SECRET", "").strip()),
            "verify_token": bool(os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip()),
            "business_account_id": bool(os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "").strip()),
        },
        "approved_templates": list(APPROVED_TEMPLATES.keys()),
    }


def list_inbound_messages(role: str) -> dict[str, Any]:
    _require_md(role, "view inbound WhatsApp messages")
    from agent_core.whatsapp_cloud.inbound_store import get_whatsapp_inbound_store

    return {"messages": get_whatsapp_inbound_store().list_all()}


def queue_outbound_draft(role: str, username: str, template_name: str, to_number: str, params: dict[str, Any]) -> dict[str, Any]:
    _require_md(role, "queue an outbound WhatsApp message")
    from agent_core.whatsapp_cloud.outbound_draft_store import get_whatsapp_outbound_draft_store
    from agent_core.whatsapp_cloud.outbound_templates import render_template

    render_template(template_name, params)  # validates the template name + params up front
    return get_whatsapp_outbound_draft_store().save_draft(template_name, to_number, params, created_by=username)


def list_outbound_drafts(role: str, status: str | None = None) -> dict[str, Any]:
    _require_md(role, "view outbound WhatsApp drafts")
    from agent_core.whatsapp_cloud.outbound_draft_store import get_whatsapp_outbound_draft_store

    return {"drafts": get_whatsapp_outbound_draft_store().list_all(status)}


def approve_outbound_draft(draft_id: str, role: str, username: str) -> dict[str, Any]:
    _require_md(role, "approve an outbound WhatsApp message")
    from agent_core.whatsapp_cloud.outbound_draft_store import get_whatsapp_outbound_draft_store
    from agent_core.whatsapp_cloud.outbound_templates import send_approved_template

    store = get_whatsapp_outbound_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no outbound draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")

    send_result = send_approved_template(record["template_name"], record["to_number"], record["params"], approved_by=username)
    decided = store.decide(draft_id, "approved", decided_by=username, send_result=send_result)

    from agent_core.integrations.audit_log import record_decision

    record_decision("whatsapp_outbound", draft_id, "approved", username, extra={"send_status": send_result.get("status")})
    return decided


def reject_outbound_draft(draft_id: str, role: str, username: str, reason: str | None = None) -> dict[str, Any]:
    _require_md(role, "reject an outbound WhatsApp message")
    from agent_core.whatsapp_cloud.outbound_draft_store import get_whatsapp_outbound_draft_store

    store = get_whatsapp_outbound_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no outbound draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")
    decided = store.decide(draft_id, "rejected", decided_by=username)

    from agent_core.integrations.audit_log import record_decision

    record_decision("whatsapp_outbound", draft_id, "rejected", username, reason=reason)
    return decided
