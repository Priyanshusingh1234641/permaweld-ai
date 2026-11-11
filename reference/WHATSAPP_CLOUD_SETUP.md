# WhatsApp Cloud API setup — MASTER TASK v4, Phase 6

This is Meta's own official WhatsApp Cloud API — a separate integration
from the existing Twilio/Green API/CallMeBot sender already configured
under Settings → WhatsApp (`utils/whatsapp_sender.py`). It is **built in
full but kept structurally disabled**: `WHATSAPP_ENABLED` must be the
literal string `true` for any outbound message to leave the local TEST
MODE outbox, and the existing automation kill switch still applies on
top of that. Today, with nothing configured, every path is a safe no-op.

## Why this isn't live yet

The inbound webhook needs a **public HTTPS URL** that Meta's servers can
reach — the office PC today has none. `reference/HOSTING_STAGE1_SETUP.md`
(MASTER TASK v4 Phase 10) is the concrete, step-by-step prep for this —
a Cloudflare Tunnel scoped to only this one webhook path (see its own §2
and `reference/hosting/cloudflared_config.yml.example`). That phase is
prep only, not executed — the tunnel still needs to actually be set up
by the owner before Meta can deliver anything here at all, regardless of
any other setting below.

## What the owner needs to do, in order

1. **Create a Meta App** at [developers.facebook.com](https://developers.facebook.com/)
   with the WhatsApp product added.
2. **Get a test phone number** (Meta provides one free for development)
   or register a real business number under WhatsApp → API Setup.
3. **Note three values** from the Meta App dashboard:
   - the **temporary/permanent access token** → `WHATSAPP_ACCESS_TOKEN`
   - the **Phone Number ID** (not the phone number itself) → `WHATSAPP_PHONE_NUMBER_ID`
   - the **WhatsApp Business Account ID** → `WHATSAPP_BUSINESS_ACCOUNT_ID`
4. **Find the App Secret** under App Settings → Basic → App Secret →
   `WHATSAPP_APP_SECRET` (used to verify every inbound delivery really
   came from Meta — see below).
5. **Choose your own verify token** — any random string you pick
   yourself, not provided by Meta → `WHATSAPP_VERIFY_TOKEN`.
6. Set all five in the root `.env` (names only exist in `.env.example`
   today, with no values) and restart the FastAPI/Express services.
7. **Once the Cloudflare Tunnel from `reference/HOSTING_STAGE1_SETUP.md` §2 is actually running**, configure the webhook in
   the Meta App dashboard (WhatsApp → Configuration):
   - Callback URL: `https://<your-public-url>/api/whatsapp-cloud/webhook`
   - Verify Token: the exact value you set as `WHATSAPP_VERIFY_TOKEN`
   - Subscribe to the `messages` field.
8. **Only after confirming everything works** (inbound messages are
   being correctly routed to drafts, reviewed under
   Settings → WhatsApp → "WhatsApp Cloud API", and the owner is ready
   for real outbound sends), set `WHATSAPP_ENABLED=true`. Until then,
   leave it `false` — this is the owner's own decision to make, never
   something changed automatically on their behalf.

## How inbound messages are handled

A text message is routed to the **Smart RFQ Quote Agent** (Phase 1) — it
becomes an RFQ draft, reviewed exactly like one pasted into the app
directly, just tagged `created_by: whatsapp:<their number>`.

A photo is routed to **Challan Vision OCR** (Phase 3) — treated exactly
like a challan photo uploaded through the Document Reader page, same
draft review flow, same tag.

Every inbound delivery is deduplicated by Meta's own message ID — a
retried delivery (Meta's webhook is at-least-once) is never processed
twice.

## How outbound messages are handled

Only three pre-approved templates exist today (see
`agent_core/whatsapp_cloud/outbound_templates.py`) — never arbitrary
free text. An MD queues a draft (template + recipient + params), reviews
it under Settings → WhatsApp, and approves or rejects it. Approving
still only records a TEST MODE outbox entry while `WHATSAPP_ENABLED` is
false or the kill switch is active — exactly the same structural
guarantee every other outbound path in this app already has.

## Security

Every inbound delivery's `X-Hub-Signature-256` header is verified
against `WHATSAPP_APP_SECRET` (HMAC-SHA256 over the raw request body) in
Express, before FastAPI ever sees it — a request without a valid
signature is rejected with 403 and never forwarded. The one-time GET
subscription handshake is verified against `WHATSAPP_VERIFY_TOKEN`
separately. Neither check can be bypassed by omitting the corresponding
env var — an unset `WHATSAPP_APP_SECRET`/`WHATSAPP_VERIFY_TOKEN` means
every delivery/handshake is rejected, never silently accepted.
