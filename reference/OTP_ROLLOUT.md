# Email OTP Login — Rollout Plan

Status: **Stage 2 live** (2026-12-04, Variant A) — `priyanshu@permaweld.com`,
`lijo@permaweld.com`, `manikantan@permaweld.com`, `jagdish@permaweld.com`,
and `manju@permaweld.com` are each asked for a code, once per IST calendar
day, on a new/untrusted browser. Raghavendra and UP Sir remain unenforced
(not in Variant A's list). Stage 3 below is **prepared, not enabled**.

## How enforcement works (for reference)

Two independent knobs, both in `.env`:
- `LOGIN_EMAIL_CODE_MODE` — `off` | `new_device` | `every_login`. Whether a
  code is ever possible at all.
- `LOGIN_EMAIL_CODE_ENFORCED_EMAILS` — comma-separated list of **person**
  emails (case-insensitive), or `*` for everyone. Who it actually applies
  to.

A person not on the enforced list logs in with password only, regardless
of mode. `LOGIN_TRUSTED_DEVICE_EXPIRY=end_of_day_ist` means a trusted
browser is re-asked at the next IST midnight, not after 30 days.

**The allowlist is now split in two** (added just before Stage 2, owner
request — see "Why two allowlists" below):
- `LOGIN_CODE_ALLOWED_RECIPIENTS` — gates ONLY the login-code send path
  (checked as a union with the general list below). This is the one to
  widen when enforcing a new person.
- `LIVE_SEND_ALLOWED_RECIPIENTS` — gates EVERY other automated sender in
  this app (daily report, critical alerts, manual stock report). Stays at
  `priyanshu@permaweld.com` only, untouched by OTP rollout stages.

Both are enforced server-side, independent of `LOGIN_EMAIL_CODE_MODE`:
`LIVE_SEND_ENABLED` must be `true`, and the specific send path's allowlist
must cover the recipient, or the send is diverted to the test-mode outbox
and the login is blocked (never a silent skip) with an alert to md.
**Every stage below must add each newly enforced person's email to
`LOGIN_CODE_ALLOWED_RECIPIENTS`, never to `LIVE_SEND_ALLOWED_RECIPIENTS`.**

### Why two allowlists (not just one)

Before this split, widening `LIVE_SEND_ALLOWED_RECIPIENTS` to cover desk
staff for OTP would have ALSO widened every other sender to them, since it
was one flat gate shared by all of them. An audit done before Stage 2 (see
git history, "Split login-code allowlist…") found that today nothing else
targets these addresses — but the risk was real: a later, unrelated change
to the daily report's or an alert's own recipient config would no longer
have been caught by anything. `LOGIN_CODE_ALLOWED_RECIPIENTS` is a second,
narrower list that ONLY the dedicated `POST /notifications/send-login-code`
route may consult — enforced structurally (a separate route, never a
request field any caller can set), not by convention. Every other sender
keeps checking only `LIVE_SEND_ALLOWED_RECIPIENTS`.

## Every real person, every login (masked email), checked 2026-12-04

| Login (shared account) | Person | Email (masked) | In Variant A's enforced list? |
|---|---|---|---|
| desk1 | Lijo | l\*\*o@permaweld.com | ✅ enforced |
| desk1 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | ✅ enforced |
| desk2 | Mani | m\*\*\*\*\*\*\*\*n@permaweld.com | ✅ enforced |
| desk2 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | ✅ enforced |
| desk3 | Jagdish | j\*\*\*\*\*h@permaweld.com | ✅ enforced |
| desk3 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | ✅ enforced |
| desk4 | Manju | m\*\*\*u@permaweld.com | ✅ enforced |
| desk4 | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | ✅ enforced |
| RAGHAVENDRA (md) | Raghavendra | r\*\*\*\*\*\*\*\*\*a@permaweld.com | not enforced |
| RAGHAVENDRA (md) | UP Sir | u\*@permaweld.com | not in the confirmed list at all — stays unenforced |
| RAGHAVENDRA (md) | Priyanshu | p\*\*\*\*\*\*\*u@permaweld.com | ✅ enforced |

**No missing or invalid emails, no mismatches found** (re-checked twice
against the owner's confirmed list before enabling Stage 2).

## Stage 2 — ENABLED, Variant A (2026-12-04)

```
LOGIN_EMAIL_CODE_MODE=new_device
LOGIN_EMAIL_CODE_ENFORCED_EMAILS=priyanshu@permaweld.com,lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com
LOGIN_TRUSTED_DEVICE_EXPIRY=end_of_day_ist
LOGIN_CODE_ALLOWED_RECIPIENTS=priyanshu@permaweld.com,lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com
LIVE_SEND_ALLOWED_RECIPIENTS=priyanshu@permaweld.com
```

Variant B (same, + Raghavendra) was prepared but not chosen:
```
LOGIN_EMAIL_CODE_ENFORCED_EMAILS=priyanshu@permaweld.com,lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com,raghavendra@permaweld.com
LOGIN_CODE_ALLOWED_RECIPIENTS=priyanshu@permaweld.com,lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com,raghavendra@permaweld.com
```

**Verified before/after enabling:**
- Deliverability: one real test email each to lijo@, manikantan@, jagdish@,
  manju@ — all 4 confirmed sent (real SMTP `250 OK`, separate single-
  recipient sends, never a bulk send).
- Enforcement, read-only against the live config: all 5 enforced emails
  return `isLoginEmailCodeEnforced() == true`; Raghavendra and UP Sir
  return `false`.
- Live via `test_qa` (temporary person records, never a real account's
  password/token): Raghavendra and UP Sir log in immediately, no code;
  Priyanshu's enforced path correctly returned `pendingTwoFactor` and sent
  through the new dedicated `/notifications/send-login-code` route
  (confirmed in FastAPI logs); a wrong code was correctly rejected
  ("Incorrect code.").
- Daily-expiry logic, admin one-time bypass, and the break-glass CLI were
  re-confirmed via hermetic/direct-function checks (simulated clock, and
  `issueBypassCode`/`consumeBypassCode` called directly) rather than a
  second live email round — these mechanisms are unchanged by Stage 2
  (only WHO is enforced changed, not HOW enforcement/bypass/expiry work).
- The owner separately verified the real end-to-end code flow themselves
  in the browser (correct-code login, same-browser-later-today skip) —
  not independently re-confirmed by a relayed code in this session.
- `test_qa` fully reverted (0 people, inactive) after every check; every
  action audited correctly.

## Stage 3 — everyone (not enabled)

```
LOGIN_EMAIL_CODE_MODE=new_device
LOGIN_EMAIL_CODE_ENFORCED_EMAILS=*
LOGIN_TRUSTED_DEVICE_EXPIRY=end_of_day_ist
LOGIN_CODE_ALLOWED_RECIPIENTS=priyanshu@permaweld.com,lijo@permaweld.com,manikantan@permaweld.com,jagdish@permaweld.com,manju@permaweld.com,raghavendra@permaweld.com,up@permaweld.com
LIVE_SEND_ALLOWED_RECIPIENTS=priyanshu@permaweld.com
```

`every_login` (code on every login, not just new devices) is a further,
separate tightening — not part of this plan; only raise it if the owner
asks for it specifically, since it's materially more disruptive than
`new_device`.

## Rollback (any stage → off)

```
LOGIN_EMAIL_CODE_MODE=off
```

Leaving `LOGIN_EMAIL_CODE_ENFORCED_EMAILS`, `LOGIN_TRUSTED_DEVICE_EXPIRY`,
and `LOGIN_CODE_ALLOWED_RECIPIENTS` in place is harmless — all three are
only ever consulted when `LOGIN_EMAIL_CODE_MODE` isn't `off`. Restart per
CLAUDE.md after editing. No code changes needed for a rollback at any
stage.

## Break-glass — if every md person is locked out

The admin UI's own bypass-code button (`POST /users/:username/people/
:personId/login-bypass`) is `requireMd` — useless if every md person is
the one locked out. Local CLI command for exactly this case,
`server/scripts/adminSetup.ts issue-login-bypass <username> <personId>`
(tested, `server/scripts/adminSetup.test.ts`; re-confirmed live 2026-12-04):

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

## Deliverability check — done for Stage 2's 4 new addresses (2026-12-04)

One real test email each to lijo@permaweld.com, manikantan@permaweld.com,
jagdish@permaweld.com, manju@permaweld.com — all 4 sent successfully
(real SMTP `250 OK`, confirmed via a one-off script calling
`report_sender.send_email_with_pdf()` directly, never a bulk send, never
touching the real `.env`'s allowlist for the check itself).

For Stage 3 (Raghavendra, UP Sir), repeat the same one-at-a-time pattern
before enabling — do not run until the owner approves the specific
address(es).

## Message for the team (English, short)

> Starting soon, when you log in on a new or unrecognized browser you may
> be asked for a 6-digit code sent to your email — just check your inbox
> and enter it. Once you've done this on a device, you won't be asked
> again until the next day. If you don't receive a code or it doesn't
> work, contact Priyanshu.
