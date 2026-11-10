"""WhatsApp Cloud API — inbound message parsing + routing, MASTER TASK
v4, Phase 6.

Parses Meta's real webhook payload shape (entry[].changes[].value.
messages[]) and routes each message to the EXISTING agents this app
already built — never a third, duplicate RFQ/OCR implementation:
  - a text message -> the Smart RFQ Quote Agent (Phase 1,
    agent_core.quotation.rfq_agent.build_rfq_draft + rfq_draft_store).
  - an image message -> Challan Vision OCR (Phase 3,
    document_reader.extract_challan_from_image + challan_matcher +
    challan_draft_store) — a WhatsApp photo of a delivery challan is
    exactly the Phase 3 use case, just a different upload channel.
Every draft created this way is created_by=f"whatsapp:{from_number}" —
visibly distinct from a desk-entered draft, still reviewed by a human
before anything is saved, exactly like every other channel.
"""
from __future__ import annotations

from typing import Any


def parse_webhook_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extracts every real message object from Meta's (possibly nested,
    possibly batched) webhook payload. Returns [] for a payload with no
    messages (e.g. a delivery-status-only callback) — never raises on
    an unexpected/malformed shape, since Meta's webhook expects a 200
    regardless."""
    messages: list[dict[str, Any]] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                messages.append(msg)
    return messages


def route_inbound_message(message: dict[str, Any]) -> dict[str, Any]:
    """Returns {"routed_to": "rfq_agent"|"challan_ocr"|"unsupported",
    "result": <the created draft, or an error/skip reason>}. Never
    raises — a malformed or unsupported message type is reported, not
    thrown, so one bad message in a batch never drops the rest."""
    from_number = message.get("from", "")
    msg_type = message.get("type")

    if msg_type == "text":
        text = (message.get("text") or {}).get("body", "")
        return _route_text(text, from_number)

    if msg_type == "image":
        media_id = (message.get("image") or {}).get("id")
        return _route_image(media_id, from_number)

    return {"routed_to": "unsupported", "result": {"status": "SKIPPED", "reason": f"message type {msg_type!r} is not handled"}}


def _route_text(text: str, from_number: str) -> dict[str, Any]:
    from agent_core.quotation.rfq_agent import build_rfq_draft
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    draft = build_rfq_draft(text, role="md")
    if draft.get("status") != "OK":
        return {"routed_to": "rfq_agent", "result": draft}

    record = get_rfq_draft_store().save_draft(draft, text, created_by=f"whatsapp:{from_number}")
    return {"routed_to": "rfq_agent", "result": record}


def _route_image(media_id: str | None, from_number: str) -> dict[str, Any]:
    if not media_id:
        return {"routed_to": "challan_ocr", "result": {"status": "ERROR", "reason": "no media id on this image message"}}

    from agent_core.whatsapp_cloud.media import download_media

    try:
        image_bytes, mime_type = download_media(media_id)
    except Exception as exc:  # noqa: BLE001 — a real download failure is reported, never crashes the webhook
        return {"routed_to": "challan_ocr", "result": {"status": "ERROR", "reason": f"could not download media: {exc}"}}

    image_type_map = {"image/jpeg": "image/jpeg", "image/png": "image/png", "image/webp": "image/webp"}
    image_type = image_type_map.get(mime_type, "image/jpeg")

    from document_reader import extract_challan_from_image

    from agent_core.document_intake.challan_draft_store import get_challan_draft_store
    from agent_core.document_intake.challan_matcher import build_challan_match_report

    extraction = extract_challan_from_image(image_bytes, image_type)
    match_report = build_challan_match_report(extraction)
    record = get_challan_draft_store().save_draft(extraction, match_report, f"whatsapp:{media_id}", created_by=f"whatsapp:{from_number}")
    return {"routed_to": "challan_ocr", "result": record}


def process_webhook_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The one function the webhook endpoint calls. Idempotent by
    Meta's own message id (at-least-once delivery is expected and
    handled here, not left to the caller)."""
    from agent_core.whatsapp_cloud.inbound_store import get_whatsapp_inbound_store

    store = get_whatsapp_inbound_store()
    results: list[dict[str, Any]] = []

    for message in parse_webhook_payload(payload):
        message_id = message.get("id")
        if not message_id:
            continue
        if store.already_processed(message_id):
            results.append({"message_id": message_id, "status": "skipped_duplicate"})
            continue

        routing = route_inbound_message(message)
        from_number = message.get("from", "")
        msg_type = message.get("type")
        text = (message.get("text") or {}).get("body") if msg_type == "text" else None
        media_id = (message.get("image") or {}).get("id") if msg_type == "image" else None

        store.record(message_id, from_number, msg_type, text, media_id, routing["routed_to"], routing["result"])
        results.append({"message_id": message_id, "status": "processed", **routing})

    return results
