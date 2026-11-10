"""WhatsApp Cloud API — webhook verification, MASTER TASK v4, Phase 6.

Two real, separate Meta webhook security checks, never conflated:
1. The one-time GET subscription handshake (`hub.mode`/`hub.verify_token`/
   `hub.challenge`) — proves whoever configured the webhook URL in Meta's
   App Dashboard knows our own chosen verify token.
2. Every POST delivery's `X-Hub-Signature-256` header — an HMAC-SHA256
   of the EXACT raw request body, keyed with the app secret — proves
   each individual delivery really came from Meta, not just once at
   setup time. Must be computed over the raw bytes Meta sent, before
   any JSON re-serialization (re-encoding a parsed-and-rebuilt JSON
   body can legitimately differ byte-for-byte and would make a
   genuine delivery look invalid).
"""
from __future__ import annotations

import hashlib
import hmac


def verify_subscription(mode: str | None, token: str | None, expected_verify_token: str) -> bool:
    """True only when this is a real "subscribe" handshake carrying the
    exact verify token we configured in Meta's dashboard — never a
    fuzzy or partial match."""
    if not expected_verify_token:
        return False
    return mode == "subscribe" and token == expected_verify_token


def verify_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """`signature_header` is the raw `X-Hub-Signature-256` header value,
    shaped `sha256=<hex digest>`. Returns False (never raises) for any
    malformed header, a missing app_secret, or a genuine mismatch —
    constant-time compare via hmac.compare_digest, never `==`."""
    if not app_secret or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False
    provided_digest = signature_header[len("sha256="):].strip()
    expected_digest = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    try:
        return hmac.compare_digest(provided_digest, expected_digest)
    except (TypeError, ValueError):
        return False
