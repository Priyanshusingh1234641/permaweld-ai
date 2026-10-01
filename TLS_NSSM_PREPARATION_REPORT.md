# TLS/HTTPS and Permanent Service Supervision — Preparation Report

Continues `PRODUCTION_FINALIZATION_PLAN.md`'s two remaining blockers.
**Neither blocker is closed as of this report.** Both were investigated,
verified, and prepared as far as safely possible; neither a live TLS
cutover nor an NSSM service installation was performed, for the reasons
detailed below. No live service was stopped or restarted, no production
environment variable was changed, no certificate was overwritten, and
`PermaweldDailyBackup`/`PermaweldHealthCheck`/the three recovery tasks
were all re-confirmed unchanged throughout.

---

## 1. What was implemented

- **`setup_nssm_services.ps1`** (new) — the complete, ready-to-run NSSM
  service configuration for all three processes (`PermaweldFastAPI`,
  `PermaweldExpress`, `PermaweldNextApp`). Not executed (see §4/§5).
- **Nothing else was changed.** `next-app/server.js`, `next-app/package.json`'s
  `start:tls` script, and `next-app/.gitignore`'s `/certs/` exclusion
  already existed from the prior TLS preparation turn and were
  re-verified, not modified.

## 2. What was tested

**TLS, re-verified fresh, fully isolated (new scratch instances, ports
`4997`/`3001`/`3443` — never the live `4000`/`3000`/`8000`)**:
- HTTPS handshake against the real cert: `openssl s_client` →
  `Verify return code: 0 (ok)`.
- `next-app`'s `/login` over HTTPS → `200`.
- Production-mode CORS lockdown, live: a cross-origin request to the
  isolated Express instance carries no `Access-Control-Allow-Origin`
  header; a same-origin (proxy-path) call still succeeds.
- **Session refresh, end-to-end, over HTTPS → next-app's proxy → Express
  → JWT verify → user lookup**: a refresh token minted for the real
  `test_qa` QA account (via `signRefreshToken()` — this never touches or
  needs that account's actual password) was accepted and returned a
  fresh access token (`role: "md"`, `name: "QA Test User"`).
- All isolated instances torn down immediately after; live services
  reconfirmed on their unchanged PIDs/ports throughout.

**Why no real `/login` POST was attempted — checked, not assumed**:
searched the repo for a documented `test_qa` password; found instead
`PHASE9_COMPLETION_REPORT.md`'s own record that `test_qa` is a **real,
actively-used QA account** (20 real login-history entries) whose
password is an unknown bcrypt hash, and that a prior session's attempt to
obtain a known password for it was correctly blocked. The Secure-cookie
behavior is instead evidenced the same way as the previous TLS
verification turn: `cookieOpts.secure = env.isProd` is a single boolean,
read from one module, and the live CORS-lockdown behavior above is only
possible when that same `env.isProd` is `true` — direct, not inferred
from a separate, untested code path.

**Regression suites, re-run for final confidence** (no source code
changed this turn, so no regression was expected, but verified rather
than assumed):
- `tests/test_health_monitor.py` — **23 passed**.
- Express (`server/`) — **278 passed** (32 files).
- `server`: `npx tsc -p .` — clean.
- `next-app`: `npx tsc --noEmit -p .` — clean.

**Phase 2 (NSSM) — checked, not executed**:
- Administrator access: confirmed **not available** (`IsInRole(Administrator)`
  → `False`; `rajpu` still not a member of the local `Administrators`
  group — only `Administrator` and `Permaweld`).
- NSSM: confirmed **not installed** anywhere on this machine (`where nssm`,
  `Get-Command nssm`, and the two most common install paths all checked).

## 3. Is HTTPS actually live?

**No.** `next-app/server.js` exists, is correct, and was re-verified
working in isolation (above) — but it is reachable only via the new,
unused `start:tls` npm script. The live `next-app` process is still
running the original `next start` (plain HTTP, port `3000`) — confirmed
via `Get-NetTCPConnection` showing `next-app` still on port `3000` only,
no listener on `3443` anywhere on the real system. **No browser can reach
this app over HTTPS today.**

## 4. Are NSSM services actually installed and running?

**No.** `setup_nssm_services.ps1` was written but never executed — NSSM
is not installed, and the current session has no administrator rights
to install it or register a service even if it were. `Get-Service
Permaweld*` would return nothing (no services by that name exist). The
only supervision currently in effect is the three Scheduled Tasks
(`PermaweldFastAPI`/`Express`/`NextApp`, all confirmed `Running` right
now, live-tested last turn) plus the `health_monitor.py` active-recovery
extension — unaffected and untouched by this turn's work.

## 5. Blockers — stated plainly

### TLS blocker: no trusted certificate, no real hostname

Directly inspected: `next-app/certs/permaweld-server.crt` has `issuer ==
subject == "CN=permaweld-local-test"` — a **self-signed** certificate,
not one issued by any trusted CA. There is no registered domain name and
no DNS control anywhere in this environment (confirmed in the original
planning phase — no domain/DNS tooling installed). Per the explicit
instruction for this task, **a self-signed certificate is not treated as
production-ready**, and the live cutover was correctly not performed.

Two ways to close this, unchanged from the original plan (§3.3):
- **Option T2 (recommended)**: a small internal CA, distributed to each
  device that needs warning-free access (`certutil -user -addstore Root`,
  no admin rights needed per device). Closes the "trusted certificate"
  half of the blocker entirely for a LAN-only deployment; does not by
  itself create a real DNS hostname (LAN IP/`localhost` remain the only
  addresses available, which is consistent with this being a LAN-only
  tool).
- **Option T3**: a real public CA (Let's Encrypt), which requires a
  registered domain name and either public port 80/443 reachability or
  DNS control — new external infrastructure not present today, and only
  worth pursuing if this app is ever meant to be reachable from outside
  the LAN.

**This is a decision for you, not something resolved by further
preparation** — the implementation (`server.js`) already supports
whatever certificate is placed at the configured paths; only the
certificate's trust origin needs to change.

### NSSM blocker: no administrator access, NSSM not installed

Two separate gates, both currently closed:
1. Administrator credentials (the `Administrator` or `Permaweld` local
   account) are required to install NSSM and to register any Windows
   Service — `rajpu` cannot self-elevate.
2. NSSM itself needs to be downloaded and installed — a direct file
   download, which itself requires its own explicit approval per this
   session's own operating rules, separate from the admin-access
   question.

`setup_nssm_services.ps1` is ready to run the moment both are available
— see §7 for the exact next steps.

## 6. Rollback procedure

**TLS (if the cutover is ever attempted)**: unchanged from
`PRODUCTION_FINALIZATION_PLAN.md` §3.4 Phase 3 — revert
`next-app/package.json`'s `start` script and `server/package.json`'s
`start` script to their pre-cutover values (one-line, git-trackable
changes), then restart both processes. Every user's pre-cutover cookie
is already invalid by the time a rollback would be needed, regardless of
whether rollback happens — re-login is required either way once a
cutover has been attempted, successful or not.

**Right now, today**: there is nothing to roll back — `next-app/server.js`
and its `start:tls` script are new, unused, inert files; the live
process never ran them. Deleting `next-app/server.js` and removing the
`start:tls` line is a complete, instant rollback of everything done in
this turn's TLS work, with zero effect on the running system.

**NSSM (once installed, if ever rolled back)**: `nssm stop
<ServiceName>` then `nssm remove <ServiceName> confirm` for each of the
three — the existing Scheduled Tasks remain registered and `Ready`
throughout (per the explicit instruction not to remove them until the
replacement services are verified), so supervision coverage is never
lost mid-rollback.

**Right now, today**: nothing to roll back here either —
`setup_nssm_services.ps1` was never executed.

## 7. Remaining steps for production readiness

1. **Decide the TLS certificate trust path** (T2 internal CA
   recommended, or T3 public CA if external reachability is ever
   needed) — a decision only you can make, not something further
   preparation resolves.
2. Once decided: generate the real certificate per that option, run the
   TLS cutover (`PRODUCTION_FINALIZATION_PLAN.md` §3.4 Phase 3) during a
   scheduled maintenance window (it invalidates every active session
   once).
3. **Get administrator access approved** (the `Administrator` or
   `Permaweld` account) for the NSSM path.
4. **Approve downloading NSSM** (from `https://nssm.cc/`) as its own,
   separate decision.
5. Once both are available: run `setup_nssm_services.ps1`, verify each
   service with `Get-Service`/`nssm status`, verify crash-restart with a
   controlled test (mirroring `PRODUCTION_RECOVERY_TEST_REPORT.md`'s
   approach — one service at a time, expected impact stated first), and
   only then remove the now-redundant Scheduled Tasks.

**Do not represent either blocker as resolved until the above actually
happens.** HTTPS is not live. NSSM services are not installed. Both are
real, confirmed, outstanding blockers — not merely open checklist items.
