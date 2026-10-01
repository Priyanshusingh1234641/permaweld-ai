# Permaweld AI — Production Finalization Plan (TLS + Process Supervisor)

**Status: PLANNING ONLY. Nothing in this document has been executed.** No
software was installed, no firewall rule was changed, no live process was
modified or restarted, and no file outside this plan was written while
preparing it. Every command below is proposed, not run — each is marked
with the approval it needs before anyone (human or agent) executes it.

This plan closes the two blockers `PRODUCTION_REMEDIATION_REPORT.md` §8
left open after the prior remediation pass:

1. **Blocker 1 — No TLS** in front of Express or next-app (audit S1), which
   is also the reason `NODE_ENV=production` (already coded and ready —
   `server/package.json`'s `start` script — but not yet applied to the
   live process) cannot safely be turned on: it would flip the auth
   cookie's `Secure` flag to `true` and immediately stop the browser from
   sending it over plain HTTP, breaking login for every user.
2. **Blocker 2 — No process supervisor** (audit E5), so none of the three
   processes auto-restart on crash or survive logout/reboot.

Both were read in full before writing this plan, along with the original
`PRODUCTION_READINESS_AUDIT.md`. No Phase 61 work, and no new product
feature, is included here — everything below is deployment/ops
configuration closing findings those two documents already named.

---

## 1. Environment Inventory (read-only, evidence for every decision below)

All of the following was gathered via read-only commands (`Get-*`,
`netstat`/`Get-NetTCPConnection`, `where`, `Get-Command`, `df`) — nothing
was changed.

### 1.1 Host

| Item | Value |
|---|---|
| Hostname | `LAPTOP-P73K6IE5` |
| OS build | `26200` (a Windows 11-era build number; `Get-ComputerInfo`'s `WindowsProductName` still reports "Windows 10 Home Single Language" — a known branding-caption lag after an in-place feature update, not a meaningful discrepancy for this plan) |
| Domain/Workgroup | `WORKGROUP` — not domain-joined |
| Disk free | `C:` 229 GB free of 378 GB; `D:` 97 GB free of 98 GB (`D:\PermaweldBackups` already lives here) — ample headroom for certs/logs/a supervisor binary |

### 1.2 Accounts and privilege

| Item | Value |
|---|---|
| Current session user | `rajpu` |
| Current session elevated? | **No** (`IsInRole(Administrator)` → `False`) |
| Local Administrators group members | `LAPTOP-P73K6IE5\Administrator`, `LAPTOP-P73K6IE5\Permaweld` — **`rajpu` is not a member at all.** |

This is a concrete, load-bearing fact: `rajpu` is a genuine standard user
here, not just UAC-restricted. Anything below that needs administrator
rights needs either the `Administrator` or `Permaweld` account's
credentials, not just "click Yes" on a UAC prompt from this session.

### 1.3 Network

| Item | Value |
|---|---|
| Real LAN IP | `Wi-Fi` — `192.168.0.4` (DHCP) — this machine is reachable on a real local network, not just `localhost` |
| Windows network category for that Wi-Fi connection | **`Public`** (`Get-NetConnectionProfile`) |
| Other adapters | Two APIPA (`169.254.x.x`) link-local adapters and a Bluetooth PAN adapter — none are real routed network paths, ignorable for this plan |

### 1.4 Current listening ports (right now, live)

| Port | Bind address | Owning PID | Process |
|---|---|---|---|
| 3000 | `::` (all interfaces) | 25344 | `next start` |
| 4000 | `::` (all interfaces) | 9484 | Express — **still the old bind**; the prior remediation's `BIND_HOST=127.0.0.1` fix is coded and built but the live process has not been restarted with it yet (deliberately — see the remediation report §4/§8) |
| 8000 | `127.0.0.1` only | 17588 | FastAPI (`uvicorn`) — correctly loopback-only already |

**Pre-flight oddity found, not caused by this inspection**: two distinct
`python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000` processes
are currently alive (PIDs `17588` and `27456`), but only `17588` actually
owns the port per `netstat`. `27456` is very likely a stray process that
lost the bind (Windows does not allow two processes to share one port
without explicit `SO_REUSEADDR`/`REUSEPORT`, which `uvicorn` does not set
here) and is sitting idle or erroring quietly. **This should be
investigated and cleaned up as its own small, separately-approved step
before the process supervisor is enabled** (§4.1, prerequisite) — a
supervisor that doesn't know about this stray process could get confused
about which FastAPI instance is "the" one to watch.

### 1.5 Firewall (read-only `Get-NetFirewallRule`/`netsh advfirewall show`; nothing changed)

| Item | Value |
|---|---|
| Firewall enabled | Domain, Private, and Public profiles all **Enabled** |
| Existing rules matching `node`/`python`/`3000`/`4000`/`8000`/`permaweld` | Two rules: **"Node.js JavaScript Runtime"** and **"python.exe"**, both **Inbound, Block, Profile: Public only** |
| Any port-specific rule (3000/4000/8000) | **None found** (`netsh advfirewall firewall show rule name=all dir=in`, full scan — zero matches). `Get-NetFirewallPortFilter` itself requires elevation and could not be queried directly; the `netsh` scan is the corroborating, non-elevated check. |

**What this means, stated carefully:** because the Wi-Fi network is
classified `Public`, the existing Node.js/python.exe block rules likely
already prevent other devices on this Wi-Fi from reaching ports
3000/4000/8000 right now — **this was not verified from a second physical
device** (out of scope for a read-only single-machine inspection), so
treat it as a probable, not confirmed, mitigating factor. It is also
**fragile**: if this network's category is ever reclassified as `Private`
(a one-click Windows prompt, or a different router presenting different
discovery metadata), that protection disappears silently with no
application-level change at all. **Do not rely on this as the real
security boundary — treat TLS + explicit firewall rules as the actual
fix, and this finding only as context for how urgent the gap is today.**

This also means: **adding a new HTTPS listener on a new port does not,
by itself, change LAN reachability** — the existing block rule is scoped
to the executable (`node.exe`), not a specific port, so a new port opened
by the same `node.exe` process is covered by the same existing block on
the Public profile. Deliberately opening that port to the LAN is a
**separate, explicit decision** or a person's already needed (§3.5).

### 1.6 Available tooling (nothing new installed to check this)

| Tool | Present? | Where |
|---|---|---|
| OpenSSL | **Yes** | `C:\...\Git\mingw64\bin\openssl.exe` (bundled with Git for Windows, already installed) |
| PowerShell `New-SelfSignedCertificate` | **Yes** | Built-in `PKI` module, ships with Windows |
| nginx / Caddy / mkcert | No | — |
| NSSM / WinSW / pm2 / forever | No | — |
| `Get-WindowsOptionalFeature` (to even check IIS availability) | **Requires elevation** — could not be checked without an admin session | — |
| PowerShell `ScheduledTasks` module (`Register-ScheduledTask`, `New-ScheduledTaskSettingsSet`, etc.) | **Yes**, and already proven to work in the current-user, non-elevated context this session — `PermaweldDailyBackup` and `PermaweldHealthCheck` were both registered this way | — |

### 1.7 Application architecture relevant to TLS

- `next-app` (port 3000) is the **only** thing a browser ever talks to
  directly. Its `next.config.ts` rewrites `/api/:path*` to
  `EXPRESS_ORIGIN` (default `http://localhost:4000`) **server-side** —
  the browser never makes a direct cross-origin request to Express.
- Express (port 4000) already defaults to binding `127.0.0.1` only
  (`server/src/config/env.ts`'s `serverBindHost`, `server/src/index.ts`) —
  coded and built, just not yet applied to the live process.
- FastAPI (port 8000) already binds `127.0.0.1` only, live, today.
- **Conclusion: exactly one TLS termination point is needed** — in front
  of `next-app` — not three. Express and FastAPI both already stay
  internal-only and need no TLS changes of their own.
- The auth cookie (`server/src/routes/auth.routes.ts:21-24`:
  `httpOnly: true, secure: env.isProd, sameSite: "strict", maxAge: 7d`)
  needs HTTPS to keep working **the moment `NODE_ENV=production` is set**
  — this is true even for purely local (`https://localhost:3000`) access,
  independent of whether the LAN-reachability question (§1.5, §3.5) is
  ever revisited. These are two separable decisions; this plan treats
  them that way throughout.

---

## 2. Decision: safest implementation for this environment

### 2.1 TLS — recommended approach

**Recommended: a custom Next.js server (`next-app/server.ts`) using
Node's built-in `https` module, terminating TLS with a self-signed
certificate (or a small internal CA, see §3.3), fronting `next-app` only.**

| Approach | New software? | Admin needed? | Notes |
|---|---|---|---|
| **Custom Next.js `https` server (recommended)** | **None** — Node's `http`/`https` are built in; `next`'s custom-server pattern is an officially supported, currently-documented feature (confirmed against the actually-installed `next@16.3.4` docs in `next-app/node_modules/next/dist/docs/01-app/02-guides/custom-server.md`, not assumed from training data) | **No** for the server change itself; binding port 443 on Windows does **not** require elevation (unlike Linux) — to be confirmed with a trivial dry run at implementation time, not assumed here | Smallest possible surface: zero new dependencies, zero new binaries, zero new services to secure or patch |
| Reverse proxy (e.g. Caddy) in front of `next-app` | Yes — one new binary | No, for the binary itself; registering it as an auto-starting service does | Caddy's automatic-HTTPS feature assumes a public domain + internet reachability for Let's Encrypt, which doesn't apply to this LAN-only deployment — would still need to be configured for an internal/self-signed cert manually, losing its main selling point |
| IIS + Application Request Routing as reverse proxy | Yes — IIS is a Windows optional feature, ARR is a separate Microsoft download | **Yes** — even *listing* installed Windows features (`Get-WindowsOptionalFeature`) required elevation and failed in this session | Heaviest option, most moving parts, most friction; not recommended |

The custom-server approach wins on "least new surface," matches this
codebase's own established pattern from the prior remediation (reuse
what's already there — Windows Task Scheduler over a new service, the
existing `AlertAgent` over a new alerting channel), and keeps the change
reviewable as a small diff to `next-app/` rather than a new piece of
infrastructure to operate.

### 2.2 Process supervisor — recommended approach (two-phase)

Registering **any** real Windows Service — via NSSM, WinSW, or a native
service wrapper — **fundamentally requires administrator rights** (`sc
create` has no non-admin path; this is an OS design constraint, not a
tool limitation). Since `rajpu` is confirmed not an administrator on this
machine (§1.2), a true Windows Service cannot be the *immediate* path
without first getting that access approved.

**Recommended: a two-phase plan.**

- **Phase A (do first — no admin, no new software, immediately
  approvable)**: a Windows Scheduled Task per process, registered in the
  current-user context exactly like `PermaweldDailyBackup` and
  `PermaweldHealthCheck` already are, using the Task Scheduler's own
  native **restart-on-failure** setting (`RestartCount`/`RestartInterval`
  — built into the `ScheduledTasks` PowerShell module, confirmed available
  in §1.6). This gets real auto-restart-on-crash today.
- **Phase B (do later, once administrator access is explicitly approved)**:
  wrap the three processes in real Windows Services via NSSM (small,
  widely-used, free, single-purpose — the audit's own suggestion) for
  boot-time start (no logon required) and instant crash detection.

| | Phase A (Scheduled Task) | Phase B (NSSM service) |
|---|---|---|
| Needs admin? | No | Yes |
| Needs new software? | No | Yes (NSSM) |
| Survives full reboot with nobody logged in? | **No** — requires an active interactive session, same documented trade-off already accepted for the backup/health-check tasks | **Yes** |
| Crash-restart latency | **Revised after dry-run testing (§4.2a): `RestartOnFailure` alone does not restart a crashed process at all** — only a genuine launch failure. Real crash recovery needs the proposed `health_monitor.py` extension (§4.2a), ~5 minutes (its poll interval) | Typically seconds — a real OS service-manager mechanism, not subject to the same limitation |
| Restart attempts | `RestartCount`/`RestartInterval` still correctly cap genuine launch-failure retries (confirmed: exactly 3, ~1 min apart, then stopped) — but see above, this isn't what protects against a real crash | Configurable, commonly unlimited with backoff |
| What it replaces | Nothing removed — today's manual terminal launches | Phase A's scheduled tasks (cleanly superseded, not left running alongside) |

**This table's "Crash-restart latency" row for Phase A was written before the dry-run
investigation in §4.2a — kept here struck through in spirit rather than silently
rewritten, so the plan's own history stays honest; §4.2a is the authoritative,
evidence-based version.**

**Revised per §4.2a's dry-run findings**: Phase A's scheduled tasks *alone*
do not close E5 in the way originally claimed here — they provide
auto-start-at-logon but not real crash recovery. Phase A **plus** the
proposed `health_monitor.py` active-recovery extension together close E5
with zero new risk surface. Phase B is still the better long-term answer
and should still be pursued once administrator access is available, but
the Phase A + health-monitor combination should not wait on it.

---

## 3. Blocker 1 — TLS/HTTPS Implementation Plan

**Status: Phase 1 (HTTPS alongside HTTP) implemented and re-verified in
full isolation (fresh scratch-port test, session refresh end-to-end
confirmed). NOT live** — the real `next-app` process still serves plain
HTTP only; no trusted certificate exists (`next-app/certs/`'s cert is
self-signed, confirmed `issuer == subject`), so the Phase 3 cutover was
correctly not performed. Full evidence: `TLS_NSSM_PREPARATION_REPORT.md`.

### 3.1 Prerequisites (get these before starting)

1. **A decision on certificate trust scope** (§3.3) — self-signed (works
   immediately, browser warning on every new device until manually
   trusted) vs. a small internal CA (one extra setup step, then no
   warnings on any machine that imports the CA root). This is a judgment
   call for you, not something to decide unilaterally — see the question
   list in §3.3.
2. **A decision on the HTTPS port** — recommended: introduce HTTPS on a
   **new** port (`3443` suggested) *alongside* the existing HTTP `:3000`
   first (§3.4, Phase 1), rather than replacing it in place. This lets
   HTTPS be tested without touching anything currently working. Cutting
   over to HTTPS-only (and/or redirecting `:3000` → `:3443`) is a
   separate, later, explicit step (§3.4, Phase 3).
3. **A maintenance window for the eventual cutover** (§3.4, Phase 3 only)
   — the moment `NODE_ENV=production` is applied to the live Express
   process, every currently-logged-in browser's existing cookie (issued
   without `Secure`) stops being valid and each user must log in again.
   This is expected, one-time, and should be scheduled (e.g. end of day),
   not sprung on active users.
4. Confirm git is clean and this plan's own future implementation commit
   can be a normal, revertible commit (consistent with §1 of the prior
   remediation) — no special prerequisite here, just noting the same
   discipline continues.

### 3.2 Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Browser certificate warnings on every device (self-signed, no CA import) | High, if self-signed is chosen and not distributed | Low (cosmetic/trust friction, not a functional break) | Offer the internal-CA option (§3.3); document the one-time per-device import step either way |
| Cutover (Phase 3) logs out every active user at once | Certain, at cutover time only | Low-medium (one re-login each) | Schedule it; announce it; it is a one-time event, not recurring |
| A typo'd cert path/permission issue prevents `next-app` from starting | Low | Medium (next-app down until fixed) | Phase 1 runs HTTPS **alongside** the existing working HTTP port — if the new listener fails, `:3000` is completely unaffected; verify with curl before treating Phase 1 as done |
| Self-signed cert accidentally committed to git | Low, if care isn't taken | Medium (not a secret exactly, but still shouldn't be versioned) | Generate certs into a new, gitignored path (e.g. `next-app/certs/`, added to `.gitignore` in the same change) |
| Firewall assumption in §1.5 is wrong and the app is already reachable from the LAN over HTTP today | Unknown (not independently verified from a second device) | Could be higher than assumed | Treat as unverified; if you know of real LAN users today, say so — it changes the urgency framing but not the plan itself |

### 3.3 Certificate — three sub-options (needs your decision)

**Option T1 — Self-signed certificate, no CA.** Fastest, zero setup
beyond the cert itself. Every browser on every device that visits
`https://<host>:3443` shows a one-time "not secure" warning until that
specific device manually trusts that specific cert (or clicks through
each time — workable but trains people to ignore warnings, not ideal
long-term).

**Option T2 — Small internal CA (recommended if more than one physical
device/browser needs warning-free access).** Generate one root CA
key+cert once; sign the server's certificate with it. Each device that
needs warning-free access imports **only the CA root** (not done here —
distributed later, per device) into its browser's trust store. On
Windows, this can be done **into the CurrentUser trust store without
administrator rights** (`certutil -user -addstore Root ca.crt` — user-
scoped, no elevation required) — meaning even desk users without admin
rights on their own machines can self-serve this import. This is the
better long-term answer if this is genuinely a multi-desk, LAN-shared
tool (§1.5 found real evidence of multiple local Windows accounts on
this machine — `Permaweld`, `Administrator`, `rajpu` — suggesting
possible shared/multi-user use, but this plan does not assume how many
*physical* devices are actually involved; that's worth confirming with
you directly).

**Option T3 — Public CA (e.g. Let's Encrypt).** Requires a real
registered domain name and either port 80/443 reachable from the public
internet or DNS control — new external infrastructure this environment
does not currently have (§1.6 found no domain/DNS tooling in use). **Not
recommended unless this app is ever meant to be reachable from outside
this LAN** — out of scope for "finalize the current, LAN-only
deployment."

**Recommendation: T2**, generated with the already-present OpenSSL
(§1.6) — zero new installs either way.

```
# NOT YET RUN — proposed commands, T2 (internal CA), for approval
# All output paths are new, would be added to next-app/.gitignore

# 1. Generate the CA (once)
openssl genrsa -out permaweld-ca.key 4096
openssl req -x509 -new -nodes -key permaweld-ca.key -sha256 -days 3650 \
  -subj "/CN=Permaweld Internal CA" -out permaweld-ca.crt

# 2. Generate the server key + CSR (CN/SAN should cover both the LAN IP
#    and localhost, so both local and LAN-desk access work without a
#    mismatch warning)
openssl genrsa -out permaweld-server.key 2048
openssl req -new -key permaweld-server.key \
  -subj "/CN=192.168.0.4" -out permaweld-server.csr
# SAN config would list: DNS:localhost, IP:127.0.0.1, IP:192.168.0.4

# 3. Sign the server cert with the internal CA (825-day validity —
#    within common browser maximum-lifetime expectations)
openssl x509 -req -in permaweld-server.csr -CA permaweld-ca.crt \
  -CAkey permaweld-ca.key -CAcreateserial -days 825 -sha256 \
  -extfile server-san.cnf -out permaweld-server.crt
```

### 3.4 Implementation phases

**Phase 1 — HTTPS available alongside existing HTTP (non-disruptive; safe
to do first)**

1. Generate the certificate (§3.3), written to a new, gitignored
   `next-app/certs/` directory.
2. Add a new `next-app/server.ts` (the officially-documented custom-server
   pattern, confirmed against the installed `next@16.3.4` docs):

```ts
// NOT YET CREATED — proposed next-app/server.ts
import { createServer as createHttpServer } from "http";
import { createServer as createHttpsServer } from "https";
import { readFileSync } from "fs";
import next from "next";

const dev = process.env.NODE_ENV !== "production";
const app = next({ dev });
const handle = app.getRequestHandler();

const HTTP_PORT = Number(process.env.PORT || 3000);
const HTTPS_PORT = Number(process.env.HTTPS_PORT || 3443);

app.prepare().then(() => {
  // Existing HTTP listener — unchanged behavior, kept during Phase 1/2
  createHttpServer((req, res) => handle(req, res)).listen(HTTP_PORT, () => {
    console.log(`> HTTP  listening on http://localhost:${HTTP_PORT}`);
  });

  // New HTTPS listener — additive, does not touch the HTTP path
  const httpsOptions = {
    key: readFileSync(process.env.TLS_KEY_PATH || "./certs/permaweld-server.key"),
    cert: readFileSync(process.env.TLS_CERT_PATH || "./certs/permaweld-server.crt"),
  };
  createHttpsServer(httpsOptions, (req, res) => handle(req, res)).listen(HTTPS_PORT, () => {
    console.log(`> HTTPS listening on https://localhost:${HTTPS_PORT}`);
  });
});
```

3. Add a new `dev:server`/`start:server` script pointing at `server.ts`
   (e.g. via `ts-node` or a pre-build step), **without changing the
   existing `dev`/`start` scripts** — so the current, working launch path
   is completely untouched until Phase 3's explicit cutover decision.
4. Add `next-app/certs/` to `.gitignore`.

**Verification (Phase 1)** — run manually, on this machine only, nothing
else touched:
```
curl -k https://localhost:3443/api/health   # or any known route
# Expect: same response the existing http://localhost:3000 gives today
```
Also confirm the existing `:3000` HTTP path is completely unaffected
(`curl http://localhost:3000` still works exactly as before).

**Rollback (Phase 1)**: delete `server.ts` and the new script entry;
nothing else was touched. The app's actual running process is untouched
throughout this phase — Phase 1 only adds new, inert files and a new
parallel listener that nothing currently depends on.

**Phase 2 — distribute trust (only if Option T2 was chosen)**

Share `permaweld-ca.crt` (the CA's public certificate only — never the
`.key` file) with each device that should see no browser warning; each
person imports it themselves, no admin rights needed
(`certutil -user -addstore Root permaweld-ca.crt`). Purely additive,
reversible per-device (`certutil -user -delstore Root <thumbprint>`).

**Phase 3 — cutover (the only phase with real, scheduled disruption;
requires your explicit go-ahead and a maintenance window)**

1. Confirm Phase 1 has been running stably in parallel for a reasonable
   period (your call how long).
2. Switch `next-app/package.json`'s `start` script to launch
   `server.ts` instead of `next start`.
3. Apply the already-built `NODE_ENV=production` start script to the
   live Express process (`server/package.json`'s `start`, already
   changed in the prior remediation — this is the step that was
   deliberately deferred pending TLS).
4. Restart both processes (Express and next-app) — **the one moment in
   this entire plan a live process actually restarts**, and only with
   your explicit approval, during the scheduled window from §3.1.
5. Optionally, once confident: redirect `:3000` → `:3443` instead of
   serving both, and/or stop serving plain HTTP at all.

**Verification (Phase 3)**:
```
# Confirm NODE_ENV really took effect
curl -s https://localhost:3443/... -I | grep -i set-cookie   # expect "Secure" flag present

# Confirm login works end-to-end over HTTPS
# (manual: log in via the browser, confirm session persists across a reload)

# Confirm Express is still loopback-only (already true, re-confirm post-restart)
netstat -ano | findstr :4000    # expect 127.0.0.1:4000 only, not 0.0.0.0/::
```

**Rollback (Phase 3)**: revert `next-app/package.json`'s `start` script
and `server/package.json`'s `start` script to their pre-cutover values
(both are one-line git-trackable changes — `git revert` the cutover
commit, exactly the pattern already proven in the prior remediation's §1
rollback demonstration), then restart both processes again. Every user's
existing (pre-cutover) cookie is already invalid by this point regardless
of rollback — re-login is needed either way once Phase 3 has been
attempted.

### 3.5 Separate, independent decision — LAN firewall exposure

**Explicitly not part of this plan's execution.** Whether to add a
firewall rule allowing inbound HTTPS from the LAN (so other desks can
reach `https://192.168.0.4:3443` directly) is a decision independent of
everything above — TLS is needed for cookie correctness regardless of who
can reach the app. If/when you want that:

```
# NOT YET RUN — only if/when you explicitly approve LAN exposure
# Requires administrator rights (the current session does not have them)
New-NetFirewallRule -DisplayName "Permaweld HTTPS (LAN)" -Direction Inbound `
  -Protocol TCP -LocalPort 3443 -Action Allow -Profile Private
# Deliberately NOT -Profile Public — keep the existing Public-profile
# block in place as defense-in-depth even if this rule is added.
```

Note this also requires the Wi-Fi network to genuinely be the one you
intend (`-Profile Private` only, never `Public`), and requires
administrator rights, same as Blocker 2 Phase B.

---

## 4. Blocker 2 — Process Supervisor Implementation Plan

**Status: Phase A (Scheduled Tasks) fully done and live-recovery-tested
— see §4.2a. Phase B (NSSM) fully prepared (`setup_nssm_services.ps1`)
but NOT executed** — administrator access still unavailable, NSSM still
not installed, both re-confirmed. No Windows Service exists yet; the
three Scheduled Tasks remain the only real supervision mechanism, and
were deliberately left untouched. Full evidence: `TLS_NSSM_PREPARATION_REPORT.md`.

### 4.1 Prerequisites

1. **Resolve the stray duplicate FastAPI process first** (§1.4) — confirm
   which of PID `17588`/`27456` should be the canonical one (almost
   certainly `17588`, the one `netstat` shows actually bound to `:8000`),
   and stop the other, **with your approval**, before Phase A registers a
   task that expects exactly one FastAPI process. Registering a
   supervisor against an already-confused process state would compound
   the confusion rather than fix it.
2. Decide whether Phase A should run **now** (no admin/install needed) or
   wait to do Phase B directly once admin access is available — they are
   not mutually exclusive; Phase A can run today and be cleanly replaced
   by Phase B later.
3. For Phase B only: administrator credentials (the `Administrator` or
   `Permaweld` local account — `rajpu` cannot self-elevate, §1.2) and
   explicit approval to install NSSM.

### 4.2 Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Phase A's scheduled task double-launches a process that's already running (e.g. registered while Express is still up from a manual terminal launch) | Medium, if sequencing is rushed | Medium (port conflict, confusing duplicate process — exactly the FastAPI situation already found in §1.4) | Stop each process cleanly first, **with approval**, then let the scheduled task be the sole launcher going forward — never run both a manual terminal launch and the scheduled task for the same process at once |
| Phase A's restart count is exhausted after repeated crashes and nobody notices | Low | Medium | Already mitigated — `PermaweldHealthCheck` (built in the prior remediation) polls `/health` every 5 minutes and alerts by email on a state change; a process that stops restarting will show as DOWN there |
| Phase B (NSSM) misconfigured service account can't reach `.env`/`data/` paths | Low-medium | Medium (service fails to start) | Configure the service's working directory and run explicitly as the same user context that already works today, verify with a manual `nssm start` test before relying on it |
| Two supervision mechanisms running at once after Phase A→B migration (task still enabled AND the new service also launching the same process) | Medium, if migration isn't done carefully | Medium (duplicate process, port conflict) | Phase B's rollout explicitly disables/deletes the Phase A scheduled task for that same process as one atomic step, not a follow-up "later" |

### 4.2a CRITICAL FINDING (post dry-run investigation) — `RestartOnFailure` does not do what §4.3 originally assumed

**Status: Phase A as originally designed in §4.3 below does NOT provide real crash-restart protection. Read this before registering anything.**

The first disposable dry-run (prior session: `PermaweldSupervisionDryRun`, action `cmd.exe /c exit 1`, `RestartOnFailure` Interval=1 min/Count=3) was triggered once and polled continuously for 5 minutes. **Zero automatic retries occurred**, despite the action failing (exit code 1) every time it was run. This was flagged as unexplained and investigated further here, per your instruction not to assume `RestartCount` guarantees retries.

**Root cause, now confirmed with both documentation and a second, direct empirical test:**

- A Microsoft-hosted MSDN/TechNet forum archive (3 independent replies, 2012 and 2020, all consistent) states plainly: *"The Task Scheduler will only re-run the task if the task **failed to start**... the actions are only considered to fail if **they cannot be started**. This is pretty dumb, but the scheduler doesn't care about the results of the actions."* ([Restarting scheduled task that has failed — Microsoft Learn archive](https://learn.microsoft.com/en-us/archive/msdn-technet-forums/4545361c-cc1f-4505-a0a1-c2dcc094109a))
- **I verified this directly with a second disposable task** (`PermaweldSupervisionDryRun2`), action pointing at a genuinely nonexistent executable path (`...\this_file_does_not_exist.exe`) — a true launch failure, as opposed to test #1's successfully-launched-but-bad-exit-code action. Triggered once at `10:29:15`, this one **did** retry automatically — at `10:30:16`, `10:31:17`, and `10:32:18` (each ≈61 seconds later, matching the configured 1-minute interval almost exactly), then correctly stopped (`Next Run Time: N/A` after the 3rd attempt, matching `Count=3`).
- **Conclusion, now confirmed by direct, reproducible evidence, not just documentation**: `RestartOnFailure` restarts a task only when Task Scheduler itself cannot **launch** the configured action (bad path, access denied, etc.). It does **not** monitor the launched process's own exit code, and therefore **will not restart Express, FastAPI, or next-app after a real crash** — in every real scenario, `cmd.exe`/`python.exe`/`node.exe` are valid, launchable executables; the service crashing *after* successfully starting is exactly the failure mode `RestartOnFailure` is blind to.
- This also fully explains, after the fact, why the original dry-run (test #1, `cmd.exe /c exit 1`) showed no retries — it was never a "manual run vs. trigger" issue as first hypothesized; it would have behaved identically if fired by the real `AtLogOn` trigger.
- A documented (if, in Microsoft's own forum's words, "pretty dumb") workaround exists: chain a second action that depends on a sentinel file the first action deletes on failure, so the *second* action's launch genuinely fails, which *does* trigger a restart. Considered and **not recommended** — it adds real fragility and complexity for a benefit the alternative below gets more simply.

**Both dry-run tasks and their XML files were deleted immediately after each test. `PermaweldDailyBackup` and `PermaweldHealthCheck` were re-confirmed `Ready` and unchanged after each test; live Express, FastAPI, and next-app were re-confirmed healthy on their original PIDs throughout. No live service, existing scheduled task, or system logging setting was modified at any point in this investigation** (the Task Scheduler Operational event log was checked — `Get-WinEvent -ListLog` — and found disabled by default on this system; it was left disabled, not enabled, consistent with your instruction).

#### Proposed alternative mechanism — extend the already-approved `health_monitor.py`, not Task Scheduler's own retry logic

**Status: IMPLEMENTED, TESTED, REGISTERED, AND LIVE-RECOVERY-TESTED.** The
three recovery tasks have since been registered (exact XML reviewed and
approved in this conversation), and a full controlled recovery test —
deliberately crashing each real service once, one at a time (next-app →
Express → FastAPI) and confirming the real, unattended mechanism
recovered it — has been run and **passed for all three** (19s, 28s, 26s
recovery respectively). FastAPI's test specifically respected the
established parent/child process relationship via a single atomic
tree-kill, not an independent kill of either PID. Full evidence in
`HEALTH_MONITOR_ACTIVE_RECOVERY_REPORT.md` (the build) and
`PRODUCTION_RECOVERY_TEST_REPORT.md` (the live test). This mechanism now
provides real, demonstrated crash recovery, not just a tested-but-inert
build.

Register the three `PermaweldExpress`/`PermaweldFastAPI`/`PermaweldNextApp` tasks largely as designed in §4.3 below (they're still needed as the actual launch targets, and `RestartOnFailure` still correctly covers the one real failure mode it's good at — the task's own action genuinely failing to launch, e.g. a typo'd path after a future edit) — but treat them as **dormant launch targets that something else triggers**, not as self-healing on their own. The "something else" is a small, reviewable extension to `health_monitor.py` (already built, already scheduled every 5 minutes via `PermaweldHealthCheck`, already the thing that notices a service is down):

- On every poll where a service is found **down** (not just the state-transition moment — repeating this each cycle is safe and cheap), additionally call `schtasks /run /tn "Permaweld<Service>"` for the corresponding task, **in addition to** its existing alert-on-transition email behavior (which stays exactly as-is — no change to when an email fires, only a new action alongside it).
- `schtasks /run` is a **direct, on-demand launch** — confirmed working reliably in every dry-run test above (both disposable tasks launched correctly every time `/run` was used; it's only the *automatic* retry-after-launch-success that doesn't work). This does not depend on, and is not subject to, the `RestartOnFailure` limitation at all.
- Safe against duplicate/overlapping launches by construction: every task in §4.3 is already configured with `MultipleInstancesPolicy: IgnoreNew` — if Task Scheduler still considers an instance "running" (e.g. a transient false-positive health check), the extra `/run` is simply ignored, not harmful.
- **Trade-off, stated plainly**: recovery latency becomes "up to 5 minutes" (health_monitor's existing poll interval), not the originally-hoped-for ~1-3 minutes. This is a real downgrade from what §4.3 assumed, but is still a large improvement over today's actual state (no recovery at all), and is honestly bounded rather than falsely assumed to be faster.
- No new admin rights, no new software, no new scheduled task beyond the three already designed — this reuses 100% already-approved, already-tested infrastructure (`health_monitor.py` + its existing test suite + `PermaweldHealthCheck`), consistent with "avoid duplicate monitoring services."
- **Not done here**: no code has been written yet. This would be a small, specific change to `health_monitor.py`'s `main()`/alerting path plus new test coverage in `tests/test_health_monitor.py` (mocking `subprocess`/`schtasks`, exactly as its existing tests already mock the email function — never actually calling `schtasks /run` during a test). Proposed for your approval as its own, separate, reviewable change before implementation.
- **Phase B (NSSM/real Windows Service), once approved, remains the better long-term answer** — a real Windows Service's own recovery actions genuinely do monitor the process and restart on crash (fundamentally different OS mechanism than Task Scheduler's). This health-monitor-driven approach is the right **interim** fix given admin access isn't available yet, not a reason to deprioritize Phase B.

### 4.3 Phase A — Scheduled Task with restart-on-failure (no admin, no install)

**Note, after the investigation above: the `RestartOnFailure` settings below are still worth keeping (they correctly cover genuine launch failures), but must not be relied on as the primary crash-recovery mechanism — see §4.2a for why, and the proposed `health_monitor.py`-driven alternative that would need to run alongside these tasks for real crash recovery.**

One task per process (`PermaweldExpress`, `PermaweldFastAPI`,
`PermaweldNextApp`), each:
- Action: run the exact same command already used today (`npm start`
  from `server/`, `python -m uvicorn main:app --host 127.0.0.1 --port
  8000` from `fastapi_service/`, `npm start` from `next-app/`).
- Trigger: "At log on" of the current user (same non-elevated,
  active-session-required trade-off already accepted and documented for
  `PermaweldDailyBackup`/`PermaweldHealthCheck`).
- Settings: `RestartCount` + `RestartInterval` — Task Scheduler's own
  native behavior when the launched process exits unexpectedly, no
  custom watchdog script needed.

```powershell
# NOT YET RUN — proposed, for approval. Example shown for Express;
# FastAPI and next-app follow the identical pattern with their own
# working directory and command.

$action = New-ScheduledTaskAction `
  -Execute "cmd.exe" `
  -Argument '/c "set "NODE_ENV=production" && npm start"' `
  -WorkingDirectory "C:\Users\rajpu\Desktop\permaweld_ai\server"

$trigger = New-ScheduledTaskTrigger -AtLogOn

$settings = New-ScheduledTaskSettingsSet `
  -RestartCount 3 `
  -RestartInterval (New-TimeSpan -Minutes 1) `
  -ExecutionTimeLimit ([TimeSpan]::Zero)   # no forced 3-day kill, this is a long-running process

Register-ScheduledTask -TaskName "PermaweldExpress" `
  -Action $action -Trigger $trigger -Settings $settings `
  -Description "Production Finalization Plan — auto-restart-on-crash for the Express API (no admin required, current-user context, mirrors PermaweldDailyBackup/PermaweldHealthCheck)"
```

**Verification (Phase A)**:
```
schtasks /query /tn "PermaweldExpress" /v /fo LIST
# Then, WITH APPROVAL: manually stop the real Express process and confirm
# the task detects the exit and restarts it within RestartInterval —
# exactly the kind of "simulate a failure, verify detection" evidence
# already produced for PermaweldHealthCheck in the prior remediation.
```

**Rollback (Phase A)**: `schtasks /delete /tn "PermaweldExpress" /f` (and
the other two task names) — reversible in seconds, no state left behind
beyond the task definition itself.

### 4.4 Phase B — Real Windows Service via NSSM (requires admin + install approval)

```powershell
# NOT YET RUN — requires (1) administrator credentials, (2) explicit
# approval to install NSSM, (3) explicit approval to run this.

# Install (one-time, admin required) — e.g. via a direct download of the
# official NSSM release, or a package manager if one is approved
# (choco install nssm / winget install nssm)

nssm install PermaweldExpress "C:\Program Files\nodejs\node.exe" "dist\index.js"
nssm set PermaweldExpress AppDirectory "C:\Users\rajpu\Desktop\permaweld_ai\server"
nssm set PermaweldExpress AppEnvironmentExtra NODE_ENV=production
nssm set PermaweldExpress AppStdout "C:\Users\rajpu\Desktop\permaweld_ai\logs\express_service.log"
nssm set PermaweldExpress AppStderr "C:\Users\rajpu\Desktop\permaweld_ai\logs\express_service_err.log"
nssm set PermaweldExpress Start SERVICE_AUTO_START
# Repeat for PermaweldFastAPI (uvicorn) and PermaweldNextApp (next start
# or server.ts, once §3.4 Phase 3 has happened)

# Then, in the same approved change: remove Phase A's scheduled tasks for
# the processes now covered by a real service, so exactly one supervision
# mechanism is ever active per process.
schtasks /delete /tn "PermaweldExpress" /f
```

**Verification (Phase B)**:
```
Get-Service Permaweld*             # Status: Running
sc query PermaweldExpress
# WITH APPROVAL: kill the process, confirm the service restarts it
# automatically within a few seconds; reboot the machine (scheduled,
# approved), confirm all three services come up with nobody logged in.
```

**Rollback (Phase B)**: `nssm remove PermaweldExpress confirm` (and the
other two) stops and deletes the service; re-register Phase A's
scheduled tasks if immediate supervision coverage is still wanted while
deciding on a different long-term approach.

---

## 5. Sequencing and what genuinely depends on what

- **Blocker 2 Phase A has no dependency on Blocker 1.** It can be
  approved and done first, immediately, with no admin rights and no new
  software — recommended as the first concrete step, since it closes a
  CRITICAL audit finding (E5) at essentially zero risk.
- **Blocker 1 Phase 1 (HTTPS alongside HTTP) also has no dependency on
  Blocker 2.** It can run in parallel with, before, or after Blocker 2
  Phase A.
- **Blocker 1 Phase 3 (the actual cutover — `NODE_ENV=production` applied
  live)** is the one step in this entire plan that touches the live,
  currently-working system and requires a scheduled window. It should
  happen only after Phase 1 has been verified stable.
- **Blocker 2 Phase B (real services)** is independent of Blocker 1, but
  is more useful done *after* Blocker 1 Phase 3, so the service
  definitions can launch the final, TLS-aware `next-app/server.ts` and
  the final `NODE_ENV=production` Express command directly, rather than
  being reconfigured twice.

**Suggested order**: Blocker 2 Phase A → Blocker 1 Phase 1 → Blocker 1
Phase 2 (if T2 chosen) → Blocker 1 Phase 3 (scheduled, approved cutover)
→ Blocker 2 Phase B (once admin access is available, replacing Phase A).

---

## 6. Explicit approval checklist

Nothing below has happened. Each line is a separate yes/no decision —
approving one does not approve the others.

- [ ] Approve generating a TLS certificate (§3.3) — and which option
      (T1 self-signed / **T2 internal CA, recommended** / T3 public CA)
- [ ] Approve adding `next-app/server.ts` and a new parallel HTTPS
      listener on port **3443** (or a different port, your call) — §3.4
      Phase 1, non-disruptive, existing `:3000` untouched
- [ ] Approve distributing the internal CA root to specific devices
      (§3.4 Phase 2) — only if T2 was chosen
- [ ] Approve a scheduled maintenance window for the cutover (§3.4 Phase
      3) — the one step that restarts live processes and logs out
      current users
- [x] Approve investigating/stopping the stray duplicate FastAPI process
      (§1.4, §4.1) before any supervisor is registered — **DONE**, though
      the investigation found it was never actually a stray process at
      all (see `FASTAPI_PROCESS_INVESTIGATION.md`); a real incident and
      recovery resulted.
- [x] Approve registering the three Phase A scheduled tasks (§4.3) —
      **DONE and LIVE-RECOVERY-TESTED** (`PRODUCTION_RECOVERY_TEST_REPORT.md`).
      Per §4.2a, `RestartOnFailure` alone would not have provided real
      crash-restart protection — the `health_monitor.py` extension below
      is what actually makes this work, confirmed live.
- [x] Approve the `health_monitor.py` active-recovery extension (§4.2a) —
      **DONE, TESTED, AND LIVE-RECOVERY-TESTED**
      (`HEALTH_MONITOR_ACTIVE_RECOVERY_REPORT.md`,
      `PRODUCTION_RECOVERY_TEST_REPORT.md`). All three services crashed
      and recovered once, one at a time: next-app 19s, Express 28s,
      FastAPI 26s (the last with its process relationship respected via
      a single atomic tree-kill). **Blocker 2 (process supervision) is
      now substantially resolved** for the "requires an active logon
      session" scope already disclosed for Phase A — reboot/logoff
      survival still requires Phase B.
- [ ] Approve pursuing Phase B (§4.4) once administrator credentials are
      available — installing NSSM, registering real Windows Services,
      and removing the Phase A tasks they replace
- [ ] (Separate, independent) Approve any firewall rule change for LAN
      reachability (§3.5) — not required for TLS/cookie correctness,
      only for intentionally allowing other LAN devices to reach the app

Until these are approved and actually carried out, the verdict from
`PRODUCTION_REMEDIATION_REPORT.md` stands unchanged: **do not represent
this system as unconditionally production-ready.**
