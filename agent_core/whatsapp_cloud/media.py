"""WhatsApp Cloud API — media download, MASTER TASK v4, Phase 6.

Meta's real two-step media fetch: GET the media_id against the Graph
API to get a short-lived URL, then GET that URL (both calls carry the
same bearer access token). Built for real, but only ever reached from
the inbound webhook path — itself unreachable today (no public HTTPS
URL yet; see reference/WHATSAPP_CLOUD_SETUP.md). Every test mocks this
function; it makes no real network call in this codebase's test suite.
"""
from __future__ import annotations

import os

GRAPH_API_VERSION = "v21.0"


def download_media(media_id: str) -> tuple[bytes, str]:
    """Returns (bytes, mime_type). Raises RuntimeError with a plain
    explanation on any failure — never returns a fabricated/empty
    result silently."""
    import requests

    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    if not access_token:
        raise RuntimeError("WHATSAPP_ACCESS_TOKEN is not configured")

    headers = {"Authorization": f"Bearer {access_token}"}
    meta_resp = requests.get(f"https://graph.facebook.com/{GRAPH_API_VERSION}/{media_id}", headers=headers, timeout=20)
    meta_resp.raise_for_status()
    meta = meta_resp.json()
    media_url = meta.get("url")
    mime_type = meta.get("mime_type", "application/octet-stream")
    if not media_url:
        raise RuntimeError(f"Meta did not return a media URL for media_id {media_id!r}")

    media_resp = requests.get(media_url, headers=headers, timeout=30)
    media_resp.raise_for_status()
    return media_resp.content, mime_type
