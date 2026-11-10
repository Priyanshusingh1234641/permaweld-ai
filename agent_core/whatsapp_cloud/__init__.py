"""WhatsApp Cloud API integration — MASTER TASK v4, Phase 6.

Built in full, but kept structurally disabled: every outbound path
checks WHATSAPP_ENABLED (this phase's own flag, separate from the
existing LIVE_SEND_ENABLED gate that already covers the Twilio/Green
API/CallMeBot sender in utils/whatsapp_sender.py) AND the existing
automation kill switch, and writes to the local TEST MODE outbox
instead whenever either blocks it — the same structural guarantee
every other outbound path in this app already has.

Requires a public HTTPS URL for Meta to reach the inbound webhook at
all — see reference/WHATSAPP_CLOUD_SETUP.md and MASTER TASK v4 Phase 10
(Hosting Stage 1). Not reachable from the public internet today.
"""
