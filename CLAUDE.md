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
