# Hosting Stage 1 — step-by-step setup for the office PC (MASTER TASK v4, Phase 10)

**Nothing in this document was executed.** No tool was installed, no account was
created, no DNS record was added, no `.env` value was changed. This is the
concrete, ordered checklist for the owner to carry out Stage 1 of
`reference/HOSTING_PLAN.md` (the policy-level plan, written earlier in this
master task) — this file exists because that plan intentionally stopped at
"what to do and why," without the file-by-file steps. Read `HOSTING_PLAN.md`
first if the *why* behind any step below isn't clear.

Two of this app's own features are **structurally blocked** until specific
pieces of this checklist are done — flagged inline below, not duplicated from
their own docs (`reference/WHATSAPP_CLOUD_SETUP.md`, Phase 5's GeM extension).

## Order of operations

1. Tailscale (private access for the 5 real desk/MD users + the GeM extension)
2. Cloudflare Tunnel (public access, scoped to ONLY the WhatsApp webhook)
3. Update the 3 hardcoded URLs inside the GeM extension
4. Connect the real office Tally once it's on this machine (not before)

Each step below is independent except step 3, which needs step 1's hostname
first, and step 4, which needs step 1's network already joined.

---

## 1. Tailscale — private access for desk1-4, md, and the GeM extension

This covers the general "reach the app from outside the office" need, and is
also the fix for the GeM Chrome extension's own reachability gap: today its
`manifest.json` and both `content.js`/`popup.js` hardcode
`http://localhost:4000` / `http://127.0.0.1:4000` as the backend address, which
only works when Chrome runs on this exact office PC. A desk user running the
extension from their **own** laptop needs a reachable address instead —
Tailscale's private network is that address.

1. Install Tailscale on the office PC: <https://tailscale.com/download> (Windows client).
2. Run `tailscale up`, sign in with the account the team will share.
3. In the Tailscale admin console, either note the office PC's assigned
   `100.x.x.x` address, or turn on MagicDNS for a stable name (e.g.
   `permaweld-office`) — either works for every step below.
4. Each desk device (and the MD's) installs the same Tailscale client and
   signs into the same tailnet. Once joined, the app is reachable at
   `http://<that address>:3000` (Next.js) — no public DNS, no TLS cert
   needed, since Tailscale's own WireGuard tunnel is already encrypted
   end-to-end.
5. (Optional, not needed for this team's size) `reference/hosting/
   tailscale_acl.json.example` in this repo is a template ACL, for later if
   the owner ever wants to restrict tailnet access beyond "any member reaches
   the office PC" — Tailscale Personal's own default already covers today's
   5 real roles correctly with zero extra configuration.
6. **Free** for up to 6 users (Tailscale Personal) — confirmed in
   `HOSTING_PLAN.md`'s own cost table; re-check their pricing page before
   relying on it if the team grows past 6.

## 2. Cloudflare Tunnel — public access, scoped to ONLY the WhatsApp webhook

**This is the one thing blocking WhatsApp Cloud API from going live at all** —
`reference/WHATSAPP_CLOUD_SETUP.md` says so explicitly: "The inbound webhook
needs a public HTTPS URL that Meta's servers can reach — the office PC today
has none. This is MASTER TASK v4 Phase 10's own scope." This step is that
public URL.

Do **not** use Tailscale for this one — Meta's own servers are not a
tailnet member and cannot be made one; this genuinely needs a real public
hostname, which is exactly Cloudflare Tunnel's job per `HOSTING_PLAN.md`'s own
"show something to someone without the Tailscale client" case (here, the
"someone" is Meta's infrastructure, not a person, but the reachability need is
identical).

1. Install `cloudflared` on the office PC: <https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/>
2. `cloudflared tunnel login` (opens a browser, authorizes against whichever
   Cloudflare account/zone the owner wants to use — this needs a domain
   already on Cloudflare; buying one is step 0 if the owner doesn't have one).
3. `cloudflared tunnel create permaweld-whatsapp` — note the tunnel UUID it prints.
4. Copy `reference/hosting/cloudflared_config.yml.example` (in this repo) to
   wherever `cloudflared` expects `config.yml` (next to the credentials file
   the previous step just created), filling in the real tunnel UUID and
   domain. **Read that file's own comments** — it deliberately exposes only
   the one path Meta needs (`/api/whatsapp-cloud/webhook`) and 404s
   everything else at Cloudflare's edge, rather than exposing this Express
   process's entire API surface to the public internet.
5. `cloudflared tunnel route dns permaweld-whatsapp whatsapp.<your-domain>`
   creates the DNS record automatically.
6. Test with `cloudflared tunnel run permaweld-whatsapp`, then install it as a
   Windows service (`cloudflared service install`) so it survives a reboot —
   `cloudflared`'s own service install covers only itself, not the
   app's own 3 processes (`PRODUCTION_READINESS_AUDIT.md` finding E5, still
   open, independent of this phase).
7. **Only once the tunnel is actually running**, follow
   `reference/WHATSAPP_CLOUD_SETUP.md` step 7 onward: give Meta the callback
   URL `https://whatsapp.<your-domain>/api/whatsapp-cloud/webhook`, and decide
   `WHATSAPP_ENABLED` only when genuinely ready — that remains the owner's own
   explicit decision, never something this session or this doc sets.
8. **Free**, no usage limit on Cloudflare's own tunnel daemon — confirmed in
   `HOSTING_PLAN.md`'s own cost table (flagged there as "verify" since
   Cloudflare's marketing page didn't render a pricing table for direct
   fetch at the time that plan was written).

## 3. Update the GeM extension's 3 hardcoded URLs

Once step 1's Tailscale hostname/address exists, a desk user who wants to run
the GeM extension from their **own** machine (not the office PC itself) needs
these three hardcoded `localhost`/`127.0.0.1` references changed to that
Tailscale address — otherwise the extension's popup/content-script calls will
simply fail to connect from anywhere but the office PC itself:

- `gem_tender_extension/manifest.json` → `host_permissions` (currently
  `http://localhost:4000/*` and `http://127.0.0.1:4000/*`)
- `gem_tender_extension/content.js` → `const BACKEND_URL = "http://127.0.0.1:4000";`
- `gem_tender_extension/popup.js` → `const BACKEND_URL = "http://localhost:4000";`

This is a manual edit the owner (or a future session, once the Tailscale
address is actually known) makes to these 3 lines — deliberately not changed
by this phase, since there is no real Tailscale address yet to put in them,
and guessing one would violate this session's own "never invent a value"
rule. A desk user working **from the office PC itself** needs no change at
all — `localhost` already works there today, exactly as it does now.

## 4. Connect the real office Tally (once it's on this machine, not before)

This is unchanged from `HOSTING_PLAN.md`'s own "Connecting the live office
Tally" section — repeated here only so this file is a complete, standalone
checklist:

1. Change `TALLY_HOST` in the root `.env` from `localhost` to the office
   Tally PC's Tailscale address (its `100.x.x.x` IP or MagicDNS name) once
   that PC has joined the tailnet from step 1.
2. Re-run and re-confirm the existing `TALLY_COMPANIES` multi-company guard
   (`utils/tally_company.py`) — it already works with any host, but must be
   re-verified the first time it points at a different machine.
3. Turn on TallyPrime's own "Allow HTTP access" setting on the real office
   PC — a one-time setting inside the TallyPrime GUI itself, not in this app.
4. **The one rule this entire document exists to protect, repeated a third
   time on purpose**: that PC's router/firewall must have **zero inbound
   ports forwarded to the internet for port 9000**, in Stage 1 or Stage 2.
   Tally is reachable only via `localhost` (today) or the private Tailscale
   overlay (once joined) — never a public address, never through the
   Cloudflare Tunnel from step 2, which has no rule mentioning port 9000 at
   all and must never gain one.

---

## What the owner still needs to decide or provide (not something this checklist can answer)

- Whether to buy a domain for the Cloudflare Tunnel hostname, and which one
  (`HOSTING_PLAN.md` already flagged domain pricing as registrar-specific,
  "verify at purchase").
- Which Cloudflare account/zone to use, if a choice exists.
- When the real office Tally PC is actually ready to be the target of step 4
  — this checklist assumes that hasn't happened yet (confirmed: this session
  still runs against a dev-machine Tally instance, not the real office one).
- Whether the GeM extension even needs step 3 at all — only relevant once a
  desk user actually wants to run it from somewhere other than the office PC.
