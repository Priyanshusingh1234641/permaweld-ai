# Hosting Plan (Part 9) — PLAN ONLY, no code or infrastructure changes

Written per the task's explicit instruction: a plan, not an implementation. **Nothing in this
document was executed** — no server was provisioned, no DNS was changed, no package was
installed, no `.env` value was edited. Every pricing figure below was checked against an
official source on 2026-11-09 (links at the end of each section); mark anything stale
"**verify**" before the owner spends money on it, since prices drift.

## 0. Baseline this plan starts from (already true today, independent of hosting)

`PRODUCTION_READINESS_AUDIT.md` (an earlier, already-completed audit in this repo) found, and
this session has not changed:
- **No process supervisor** — FastAPI/Express/Next.js are plain terminal-launched processes.
  They don't survive logout/reboot and don't auto-restart on crash (finding E5).
- **No TLS anywhere** — everything today is plain HTTP on localhost (finding, implied by E1-E7).
- **Backups are unreliable**: not on a registered scheduled task, never verified restorable,
  stored only on the same disk as the data they protect, retained by run-count not calendar age
  (findings E2-E4).
- **Tally's HTTP API has no authentication of any kind** (inherent to TallyPrime) — "trusted
  local machine only" is the only real security boundary it has (finding T7).

These four facts are **the reason this plan's one hard, non-negotiable rule exists**: Tally's
port 9000 must never be reachable from the public internet, in either stage below. Everything
else in this plan is sequencing and cost; this rule is not negotiable at either stage.

---

## Stage 1 — Office PC + Tailscale / Cloudflare Tunnel (no new server, lowest cost, do this first)

**Goal**: let the owner and the desks reach the already-running app from outside the office
network, without renting anything, while Tally and the app both stay exactly where they are
today (the office PC).

### Two different tools, two different jobs — don't conflate them
- **Tailscale** — a private mesh VPN (WireGuard-based). Only devices the owner explicitly adds
  to the same "tailnet" can reach the office PC at all; nothing is public, no DNS record is
  created for the internet, no TLS certificate is needed because traffic never leaves the
  private overlay network. Best fit for **desk1-4 + MD reaching the app from their own phone/
  laptop** — the exact audience this app already has, nobody external.
- **Cloudflare Tunnel** — the office PC runs a small daemon (`cloudflared`) that opens an
  **outbound-only** connection to Cloudflare's edge; Cloudflare then serves a real public
  hostname (e.g. a subdomain the owner buys) over HTTPS with no inbound port ever opened on the
  office router. Needed only if the owner wants to show the app to someone who does **not**
  have the Tailscale client installed (e.g. a one-off demo to an outside accountant) — that
  person does need the hostname to be public, which is a real exposure trade-off the owner
  should decide on explicitly, not a default.

**Recommendation**: Tailscale for every real desk/MD user (this is the actual present audience);
add Cloudflare Tunnel only for a specific, deliberate "show an outsider" need, and only in front
of the parts of the app the owner is comfortable being public (never Tally's own port, which
Tailscale/Tunnel are not even asked to touch in Stage 1 — Tally keeps listening on `localhost`
only, exactly as today).

### What Stage 1 does NOT fix
Installing either tool changes nothing about the 4 baseline gaps in §0 — the app still isn't
supervised, still has no TLS of its own (Tailscale's own traffic is encrypted end-to-end, which
covers the "no TLS" gap for Tailscale users specifically, but not for anyone reached via
Cloudflare Tunnel without Cloudflare's own HTTPS in front), and backups are still unreliable.
**Fixing E2-E5 is recommended regardless of which stage is chosen** — they are true on the
office PC today and will stay true under Stage 1. Wrapping the 3 processes with a Windows
service manager (e.g. NSSM) and fixing the backup schedule/off-machine copy are both small,
local, already-scoped fixes independent of any hosting decision — not part of this plan's own
work, but the natural next step before relying on remote access to a PC that isn't supervised.

### Cost — Stage 1
| Item | Price | Source |
|---|---|---|
| Tailscale Personal (up to 6 users, unlimited devices) | **Free** | [tailscale.com/pricing](https://tailscale.com/pricing) |
| Tailscale Standard (more than 6 users, if ever needed) | **$8/user/month** | [tailscale.com/pricing](https://tailscale.com/pricing) |
| Cloudflare Tunnel itself | **Free**, no usage limit | Cloudflare Zero Trust is free up to 50 users; the tunnel daemon itself carries no separate charge on either the free or paid tier (confirmed via multiple 2026-dated secondary sources; Cloudflare's own marketing page did not render a pricing table for direct fetch — **verify** on [cloudflare.com/plans/zero-trust-services](https://www.cloudflare.com/plans/zero-trust-services/) before relying on it for a commercial deployment) |

**Stage 1 total: $0/month** for the current team size (well under Tailscale's 6-user free cap:
md, desk1, desk2, desk3, desk4 = 5 real roles today).

---

## Stage 2 — Mumbai VPS + Docker + PostgreSQL + outbound-only Tally connector (only once Stage 1 isn't enough)

**Goal**: an always-on deployment that doesn't depend on the office PC being powered on,
connected, and awake — for when the owner wants 24/7 access, a real public domain for the app
itself, or to stop depending on one physical machine's uptime.

### The one rule that doesn't change from Stage 1
**Tally stays on the office PC. It is never installed on, or made reachable from, the VPS.**
The office PC becomes the thing that reaches **out** to the VPS, never the other way around —
concretely, keep the office Tally PC joined to a Tailscale network (or running an outbound
Cloudflare Tunnel) exactly as in Stage 1, and have the app's Tally-sync code on the VPS reach
Tally's port 9000 only over that private overlay address, never a public IP. The office
router/firewall should have **zero inbound ports open to the internet** for Tally, in both
stages — this is the single hard constraint this whole plan exists to protect, repeated here
because Stage 2 is the stage where someone could be tempted to port-forward 9000 "just to make
the VPS reach it directly," which must not happen.

### What moves to the VPS
FastAPI, Express, and the built Next.js app — containerized with Docker (one `docker-compose.yml`
is enough for a single VPS; no Dockerfile or compose config exists in this repo today, so this
is new work, not a lift of an existing one). A reverse proxy (Caddy or nginx) in front, with
Let's Encrypt for TLS — this is what actually closes the "no TLS" gap from §0, which Stage 1
alone does not for any Cloudflare-Tunnel-exposed traffic.

**PostgreSQL — flagged as its own, separate migration, not a checkbox of "turn on a VPS."** The
app's real data today lives in a mix of per-table JSON files, Excel registers, and a DuckDB
analytics-store file (`agent_core/analytics_store/`) — none of it is in a relational database
today. Standing up a Postgres container is trivial; migrating every reader/writer of those
existing files to it is a substantial rewrite across dozens of modules (the same scale of change
Parts 2/7 of this master task already found when evaluating smaller swaps, e.g. the Excel→Tally
sales-loader switch). **Recommend treating a Postgres migration as its own explicitly-scoped
future phase**, not something to attempt inside a hosting-plan execution.

### VPS choice (India-region, for latency)
| Provider / plan | Specs | Price | Source |
|---|---|---|---|
| AWS Lightsail, Mumbai (`ap-south-1`) — $12/mo plan | 2 vCPU, 2 GB RAM, 60 GB SSD, 3 TB transfer (**halved to 1.5 TB in Mumbai specifically** — confirmed on AWS's own pricing page) | **$12/month** | [aws.amazon.com/lightsail/pricing](https://aws.amazon.com/lightsail/pricing/) |
| AWS Lightsail, Mumbai — $24/mo plan | 2 vCPU, 4 GB RAM, 80 GB SSD, 4 TB (2 TB in Mumbai) | **$24/month** | same |
| DigitalOcean Basic Droplet — 2 GB plan | 1 vCPU, 2 GiB RAM, 50 GiB SSD | **$12/month** | [digitalocean.com/pricing/droplets](https://www.digitalocean.com/pricing/droplets) — DigitalOcean uses one global price list, so its Bangalore region costs the same as any other region |
| DigitalOcean Basic Droplet — 4 GB plan | 2 vCPUs, 4 GiB RAM, 80 GiB SSD | **$24/month** | same |

Given this app's current real-data footprint (`data/` ≈ 121 MB per the production-readiness
audit) and that Docker + Postgres + Python + Node all need to run on the same box, the **2 GB
plan is tight but workable to start; 4 GB is the safer real recommendation** once Postgres is
added. DigitalOcean's Bangalore region and Lightsail's Mumbai region are both genuinely
India-local (lower latency than a US/EU region) — picking between them is a toss-up the owner
can make on existing-account/support-preference grounds; this plan does not have a strong
reason to prefer one over the other at this scale.

### Backups, this stage
Automated `pg_dump` (once Postgres exists) plus the existing JSON/Excel backup logic, both
shipped to a destination that is **not the VPS itself** — e.g. the VPS's provider-level snapshot
feature (a paid add-on on most providers — check the specific provider's current snapshot price
before committing, "**verify**") or a small off-VPS object-storage bucket. This directly
addresses E2-E4 from §0, which Stage 1 alone does not.

### Cost — Stage 2 (additive to Stage 1's tools, which still cover office-PC access)
| Item | Price | Source |
|---|---|---|
| VPS (4 GB recommended) | **$24/month** | see table above |
| Domain name (.com or .in) | **~$10-15/year — verify at purchase**, registrar-dependent | not independently verified this pass — domain registrar pricing is too provider-specific and promo-driven to pin down here; the owner should get a live quote before buying |
| TLS (Let's Encrypt via Caddy/nginx) | **Free** | well-established, no paid tier needed for a single domain |
| Provider snapshot/backup add-on | **Verify** — typically ~20-30% of the instance price on comparable providers (DigitalOcean's own Droplet backups are billed this way) | [digitalocean.com/pricing/droplets](https://www.digitalocean.com/pricing/droplets) states 20% (weekly) / 30% (daily) of the Droplet price for its own backup feature — use as a ballpark, re-check for whichever provider is actually chosen |
| Tailscale (unchanged from Stage 1) | **Free** at current team size | as above |

**Stage 2 total, rough: ~$24-30/month plus a yearly domain fee** — meaningfully more than
Stage 1's $0, for the benefit of 24/7 uptime independent of the office PC.

---

## Connecting the live office Tally (once this moves off a dev laptop to the real machine)

This repo already has everything needed; only configuration changes, not new code:
1. `data/tally_config.json` / `.env`'s `TALLY_HOST`/`TALLY_PORT` — change `TALLY_HOST` from
   `localhost` to the real office Tally PC's Tailscale address (a `100.x.x.x` IP or its
   MagicDNS name) once that PC joins the tailnet — exactly the mechanism Stage 1/2 both already
   set up for every other purpose.
2. The existing `TALLY_COMPANIES` multi-company guard (`utils/tally_company.py`,
   `verify_target_company()`, built earlier in this master task) carries over completely
   unchanged — it was deliberately written with no assumption about `localhost`, and must still
   be re-run and re-confirmed (it will reject any company mismatch exactly as it does today) the
   first time it's pointed at a different machine.
3. TallyPrime's own "Allow HTTP access" / server-enable setting on the real office PC must be
   turned on (the same one-time setting this session confirmed was already enabled on this dev
   machine) — this is done once, in the TallyPrime GUI itself, not in this app.
4. **Repeat, because it is the one rule this whole plan protects**: that PC's router/firewall
   must have zero inbound ports forwarded to the internet for port 9000, in either stage. The
   Tally PC only ever reaches *out* through Tailscale/Tunnel; nothing ever reaches *in* to it
   from a public address.

---

## Sequencing recommendation

**Do Stage 1 first.** It costs nothing, is reversible, and immediately answers "can I check the
app from outside the office" with the lowest possible risk — it changes zero code and adds no
new attack surface beyond what Tailscale/Cloudflare's own security model already provides.
Separately, and regardless of which stage is chosen, **fix the supervisor and backup gaps (E2-
E5) on the office PC** — they are real today and remain real under Stage 1.

**Move to Stage 2 only when there's a concrete reason**: the owner wants the app reachable when
the office PC is off, wants a real public domain for a customer-facing use, or the team outgrows
what one PC can comfortably run alongside Tally itself. Stage 2 is real recurring cost and real
new complexity (Docker, a reverse proxy, eventually Postgres) — not a default upgrade path to
take just because it exists.

## What needs the owner's decision (not something this plan can answer in a vacuum)
1. Whether a Stage 2 move is wanted at all right now, or Stage 1 is sufficient for the
   foreseeable future.
2. Which VPS provider/region (DigitalOcean Bangalore vs. AWS Lightsail Mumbai) — both are
   reasonable, no strong technical reason to prefer one over the other at this scale.
3. A domain name to buy, if/when Stage 2 happens.
4. Budget sign-off for the recurring Stage 2 cost (~$24-30/month + domain), since Stage 1 is
   free and Stage 2 is a real ongoing expense.
5. Whether/when a full PostgreSQL migration is worth its own separate, dedicated phase — this
   plan deliberately does not schedule it as part of "turning on a VPS."

**No code, infrastructure, DNS, or `.env` change was made while writing this plan**, per Part
9's explicit "plan only" instruction.
