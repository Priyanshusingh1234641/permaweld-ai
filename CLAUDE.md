# Operating notes for Claude Code on this repo

## Safe restart procedure

Follow this exact order whenever FastAPI and/or Express need restarting on
this machine — do not skip steps or shortcut via a bare process kill.

1. Disable `PermaweldHealthCheck` (`schtasks //change //tn PermaweldHealthCheck //disable`) — it polls every 5 minutes and sends a real email alert on any detected state change; a restart without this can trigger an unwanted real email.
2. Stop FastAPI (`schtasks //end //tn PermaweldFastAPI`), then verify the process is *actually* dead — `schtasks //end` can report `SUCCESS` while the real `python.exe` process stays alive and still holds port 8000. Check both the port (`Get-NetTCPConnection -LocalPort 8000`) and the process (`Get-CimInstance Win32_Process -Filter "Name='python.exe'"`); if it's still there, kill the **parent** PID with `taskkill //PID <pid> //T //F` (the `//T` also kills FastAPI's child worker — never target the child alone).
3. Stop Express (`schtasks //end //tn PermaweldExpress`), same verification (port 4000, `node.exe` running `dist\index.js`), same `taskkill //PID <pid> //F` if it's still alive.
4. If any TypeScript under `server/src` changed, rebuild before restarting — `cd server && npm run build`. Restarting the Express scheduled task only relaunches whatever is already compiled into `server/dist/`; it does **not** rebuild, so a restart with stale `dist/` silently serves old code.
5. Start FastAPI first (`schtasks //run //tn PermaweldFastAPI`) and wait until it actually answers (e.g. `curl http://127.0.0.1:8000/docs` — a `401` or `200` means it's up; a connection failure means it isn't yet).
6. Then start Express (`schtasks //run //tn PermaweldExpress`), and verify it answers too (e.g. `curl http://127.0.0.1:4000/` — a `404` is fine, it just means the route doesn't exist; a connection failure means Express isn't up).
7. Re-enable `PermaweldHealthCheck` (`schtasks //change //tn PermaweldHealthCheck //enable`). Check `logs/health_monitor_log.txt`'s next poll shows "No state change" — not an alert-sent line.

Starting FastAPI before Express matters: Express's own scheduler catch-up logic calls FastAPI on boot, and starting Express first just means it burns through its own connection-refused backoff waiting — not fatal, but avoidable by following the order above.

**Next.js (`next-app/`) is not in the above — it runs as a plain
background process (`next start`), not a scheduled task, and is just
as stale-code-prone.** Confirmed live, 2026-12-02: editing files under
`next-app/` does nothing to the running app until it's rebuilt and
restarted — `next start` serves the pre-built `.next/` output, so
backend-shape changes (a route's response fields changing) can crash
the OLD compiled frontend (`TypeError: Cannot convert undefined or
null to object` from code that still expects a field the backend no
longer sends). After any `next-app/` change: `cd next-app && npm run
build`, find the running process (`Get-CimInstance Win32_Process
-Filter "Name='node.exe'"`, the one running `next start`, not the
Express `dist\index.js` one), `taskkill //PID <pid> //T //F`, then
restart it (`npm run start`, backgrounded) and verify with `curl
http://localhost:3000/`.

## Read-only verification checks — never mint a real user's token

Minting a JWT (`signAccessToken()`) for a real account (e.g. the MD account)
to exercise an authenticated endpoint is **not allowed anymore** — it was an
accepted technique earlier, but is retired per owner request, 2026-11-26.
Use the dedicated test account instead:

- **`test_qa`** (role `md`) exists exactly for this. It stays **inactive by
  default** (`active: false` in `users.json`) and carries its own strong,
  randomly-generated password (set via `server/scripts/adminSetup.ts set-password
  test_qa <password>` — never hand-edit the password hash directly, and
  never log or print the plaintext value anywhere).
- **It must never be `active` on any production deployment** (including the
  planned Stage 2 VPS in `reference/HOSTING_PLAN.md`, once that exists) — it
  is a local verification tool only.
- To run a read-only check: `server/scripts/adminSetup.ts set-active test_qa
  true`, mint/use a token for `test_qa` (never a real account) to make the
  check, then **immediately** `server/scripts/adminSetup.ts set-active
  test_qa false` — and confirm it's inactive again afterward (`adminSetup.ts
  list-users` shows `active=false` for `test_qa`) before considering the
  check done. Every toggle is audited (`user.active_changed` /
  `user.password_reset` in `data/audit_log/audit_log.jsonl`) under the
  `system (Priyanshu)` actor, never a real or impersonated user.
- If a check ever needs a role `test_qa` doesn't have, say so and ask
  whether to add another dedicated test account for that role — still never
  mint a token for a real one.

## Live UI tests — never backup/restore on live data stores while staff are online

**Incident, 2026-12-03:** a live-UI verification pass (desk1/desk2/md clicking
through the real Quotation Generator) backed up `data/quotations/quote_log.json`
and `data/quote_counter.json`, let test accounts write real quotations through
them, then restored the pre-test backup — three separate times across the
session. No real user's data was lost this time (checked: the hash-chained
`audit_log.jsonl` showed zero real-desk writes to quotations/awarded/tender/
sales during any of the backup-to-restore windows) — but a real desk user
saving a quotation *during* one of those windows would have had their save
silently erased by the restore, with no error shown to them. The test runs
also left orphaned PDF files behind on the real `data/quotations/` disk path
(`Quotation_Q-361...pdf` etc.) that the JSON restore doesn't know about and
can't clean up, because PDFs aren't part of the backed-up/restored file set.

**The rule, from now on:** a live UI/browser click-test must run against a
**separate test data location**, never a backup-then-restore cycle on the
real `data/` stores. Concretely, whichever of these fits the task:

- Point the relevant store at a test path via an env var the code already
  supports being overridden (follow the existing pattern — e.g.
  `agent_core/portal/config.py`'s `PortalPaths.under(...)`, built exactly so
  tests never touch real data — extend an env-var-driven override to the
  live app for this purpose if one doesn't exist yet for the store in
  question), or
- Run the live check against a second instance of the app (a dev server on
  different ports) pointed at a copied/seeded `data/` directory, never the
  one the live, in-use app reads from.

Backup-then-restore on the **live** `data/` store is only acceptable for a
check that makes **zero writes** (pure read-only verification). The moment a
test account is going to create/edit/delete a real record through the live
UI, that record must land in an isolated test location from the start — not
in the real store with a promise to put it back later. This applies even
when backup/restore is done carefully and verified byte-identical afterward,
because the risk isn't sloppy cleanup — it's a real user's concurrent write
landing inside the window and being overwritten by the restore, which a
careful restore cannot detect or prevent after the fact.
