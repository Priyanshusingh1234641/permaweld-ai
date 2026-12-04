# Email OTP Login — Rollout Plan

Status: **Stage 1 live** (2026-12-04) — only `priyanshu@permaweld.com` is
asked for a code, once per IST calendar day, on a new/untrusted browser.
Everyone else logs in exactly as before. Stage 2 and Stage 3 below are
**prepared, not enabled** — nothing here changes anything until the owner
edits `.env` and restarts.

## How enforcement works (for reference)

Two independent knobs, both in `.env`:
- `LOGIN_EMAIL_CODE_MODE` — `off` | `new_device` | `every_login`. Whether a
  code is ever possible at all.
- `LOGIN_EMAIL_CODE_ENFORCED_EMAILS` — comma-separated list of **person**
  emails (case-insensitive), or `*` for everyone. Who it actually applies
  to.

A person not on the enforced list logs in with password only, regardless
of mode. `LOGIN_TRUSTED_DEVICE_EXPIRY=end_of_day_ist` (Stage 1's own
addition) means a trusted browser is re-asked at the next IST midnight,
not after 30 days.

The emailed code is also gated a second time, server-side, independently
of the above: `LIVE_SEND_ENABLED` must be `true` and the person's email
must be in `LIVE_SEND_ALLOWED_RECIPIENTS`, or the send is silently
diverted to the test-mode outbox and the login is blocked (never a silent
skip) with an alert to md. **Both stages below require adding every newly
enforced person's email to `LIVE_SEND_ALLOWED_RECIPIENTS` too** — missing
this step blocks that person's login outright rather than failing open.

## Every real person, every login (masked email), checked 2026-12-04

| Login (shared account) | Person | Email (masked) | Status |
|---|---|---|---|
| desk1 | Lijo | l\*\*o@permaweld.com | OK |
| desk1 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | OK |
| desk2 | Mani | m\*\*\*\*\*\*\*\*n@permaweld.com | OK |
| desk2 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | OK |
| desk3 | Jagdish | j\*\*\*\*\*h@permaweld.com | OK |
| desk3 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | OK |
| desk4 | Manju | m\*\*\*u@permaweld.com | OK |
| desk4 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | OK |
| RAGHAVENDRA (md) | Raghavendra | r\*\*\*\*\*\*\*\*\*a@permaweld.com | OK |
| RAGHAVENDRA (md) | UP Sir | u\*@permaweld.com | OK |
| RAGHAVENDRA (md) | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | OK |

**No missing or invalid emails found.** 7 unique real people total
(Priyanshu is shared across 4 of the 5 logins): Lijo, Mani, Jagdish,
Manju, Raghavendra, UP Sir, Priyanshu. Every one of them already has a
valid-looking `@permaweld.com` address on file — Stage 2/3 have no data
gap to fix first.

## Stage 2 — add Lijo (not enabled)

```
LOGIN_EMAIL_CODE_MODE=new_device
LOGIN_EMAIL_CODE_ENFORCED_EMAILS=priyanshu@permaweld.com,lijo@permaweld.com
LOGIN_TRUSTED_DEVICE_EXPIRY=end_of_day_ist
LIVE_SEND_ALLOWED_RECIPIENTS=priyanshu@permaweld.com,lijo@permaweld.com
```

(`LIVE_SEND_ENABLED=true` is already set — unchanged.)

## Stage 3 — everyone (not enabled)

```
LOGIN_EMAIL_CODE_MODE=new_device
LOGIN_EMAIL_CODE_ENFORCED_EMAILS=*
LOGIN_TRUSTED_DEVICE_EXPIRY=end_of_day_ist
LIVE_SEND_ALLOWED_RECIPIENTS=priyanshu@permaweld.com,lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com,raghavendra@permaweld.com,up@permaweld.com
```

`every_login` (code on every login, not just new devices) is a further,
separate tightening — not part of this plan; only raise it if the owner
asks for it specifically, since it's materially more disruptive than
`new_device`.

## Rollback (any stage → off)

```
LOGIN_EMAIL_CODE_MODE=off
```

Leaving `LOGIN_EMAIL_CODE_ENFORCED_EMAILS` and
`LOGIN_TRUSTED_DEVICE_EXPIRY` in place is harmless — both are only ever
consulted when `LOGIN_EMAIL_CODE_MODE` isn't `off`. Restart per CLAUDE.md
after editing. No code changes needed for a rollback at any stage.

## Break-glass — if every md person is locked out

The admin UI's own bypass-code button (`POST /users/:username/people/
:personId/login-bypass`) is `requireMd` — useless if every md person is
the one locked out. Built a local CLI command for exactly this case,
`server/scripts/adminSetup.ts issue-login-bypass <username> <personId>`
(tested, `server/scripts/adminSetup.test.ts`):

```
cd server && npx ts-node scripts/adminSetup.ts list-people RAGHAVENDRA
cd server && npx ts-node scripts/adminSetup.ts issue-login-bypass RAGHAVENDRA <personId>
```

Prints a real, single-use, 15-minute code to the terminal only (never
written to any file or the audit log — the audit entry records who/
when/for-whom, never the code itself). Enter it at the normal login
screen's code-entry step in place of the emailed code. Requires direct
access to this machine — the same trust level as editing `.env` or
running `set-password` already does.

A second, even more direct option that needs no script at all: edit
`.env` to `LOGIN_EMAIL_CODE_MODE=off` and restart — restores password-
only login for everyone immediately, at the cost of turning OTP off
entirely until re-enabled.

## Deliverability check plan — **do not run until the owner approves**

Before enabling Stage 2 or 3, send ONE real test login-code email to
each newly-enforced address (never a bulk blast, one at a time, each
visibly confirmed delivered before moving to the next):

1. Owner approves the specific stage and the specific address list.
2. For each address: temporarily add it to `LIVE_SEND_ALLOWED_RECIPIENTS`
   (if not already), trigger one real code via the `test_qa` account
   pattern used for Stage 1's own live verification (a temporary person
   on `test_qa` whose email is the real staff address, never a real
   account's password) — never a bulk send, never more than the one
   address per approval.
3. Confirm with that person they received it (subject/sender look right,
   not in spam).
4. Remove the temporary `test_qa` person immediately after each check.

No emails go out from this plan until the owner says which addresses and
when.

## Message for the team (English, short)

> Starting soon, when you log in on a new or unrecognized browser you may
> be asked for a 6-digit code sent to your email — just check your inbox
> and enter it. Once you've done this on a device, you won't be asked
> again until the next day. If you don't receive a code or it doesn't
> work, contact Priyanshu.
