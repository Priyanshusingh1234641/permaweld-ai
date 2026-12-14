# Evening restart — 2026-12-14 ("office closed")

**Not run.** Staff (Mani, desk2) were online all day and the owner's
instruction was no restarts until "office closed" this evening. Nothing
in this document has been executed; it is the list to work through when
the word comes.

No party names or amounts appear here, so this file is safe in
`reference/`. The verification report that carries them is at
`private_docs/AWARD_ENTRY_Q007_VERIFICATION_2026-12-14.md`.

## What is waiting to go live

Three commits' worth of code is committed, tested and **not serving**:

| Commit | Needs | Why a restart is required |
|---|---|---|
| `bc234f9` PermaBot Phase 1 | FastAPI + Next.js | Provenance, eval candidates, Customer 360 are all in `agent_core/` (FastAPI) and the provenance line is rendered by Next.js. |
| `630ba03` Awarded autofill + edit | FastAPI + Express + Next.js | Spans all three. The frontend calls `PUT /tender/awarded/{offer_no}`, which does not exist in the running Express/FastAPI yet. |
| This change (award follow-up + audit guard) | FastAPI + Next.js | `linking.py` and `store.py` are FastAPI; the Unit box and the category note are Next.js. No `server/src` change, so Express needs no rebuild. |

**`630ba03` is the one that makes a partial restart dangerous.** Restart
Next.js alone and the new award form calls a PUT route the old backend
does not serve. Restart FastAPI alone and the old compiled frontend never
sends `items`. Do the whole list or none of it.

## The order

Follow CLAUDE.md's procedure. Written out with this evening's specifics:

1. **Disable the health check.**
   `schtasks //change //tn PermaweldHealthCheck //disable`
   It polls every 5 minutes and sends a **real email alert** on any state
   change. Do this first, before anything stops.

2. **Stop FastAPI** — `schtasks //end //tn PermaweldFastAPI`, then
   **verify it is actually dead**. `schtasks //end` reports `SUCCESS`
   while `python.exe` keeps running and keeps port 8000:
   - `Get-NetTCPConnection -LocalPort 8000`
   - `Get-CimInstance Win32_Process -Filter "Name='python.exe'"`
   - still alive → `taskkill //PID <parent pid> //T //F`. The **parent**,
     with `//T` so the child worker goes too. Never the child alone.

3. **Stop Express** — `schtasks //end //tn PermaweldExpress`, same
   verification: port 4000, the `node.exe` running `dist\index.js`,
   `taskkill //PID <pid> //F` if it survives.

4. **No Express rebuild needed this time — but confirm it.** `630ba03`
   did change `server/src/routes/tender.routes.ts` and rebuilt `dist/`
   afterwards; today's follow-up changes no TypeScript at all. Verified
   2026-12-14: the newest file in `server/dist/` (11:45) is newer than the
   newest in `server/src/` (11:39), so the compiled output is current.
   Re-check before skipping the build, because a restart does **not**
   rebuild and stale `dist/` serves old code silently:
   ```powershell
   Get-ChildItem server/src  -Recurse -File        | Sort LastWriteTime -Desc | Select -First 1
   Get-ChildItem server/dist -Recurse -File -Filter *.js | Sort LastWriteTime -Desc | Select -First 1
   ```
   If `src` is newer than `dist`, run `cd server && npm run build` here.

5. **Start FastAPI first** — `schtasks //run //tn PermaweldFastAPI` —
   and wait until it really answers:
   `curl http://127.0.0.1:8000/docs` → `200` or `401` means up; a
   connection failure means not yet. FastAPI runs with
   `cwd=fastapi_service/`; do not launch it by hand from the repo root.

6. **Then Express** — `schtasks //run //tn PermaweldExpress` — and
   `curl http://127.0.0.1:4000/` (a `404` is fine, it means the route
   does not exist; a connection failure means Express is down).
   FastAPI before Express matters: Express's scheduler catch-up calls
   FastAPI on boot.

7. **Next.js LAST, and it needs a build.** Not a scheduled task, so it is
   the easiest step to forget:
   ```
   cd next-app && npm run build
   ```
   then find the running process — `Get-CimInstance Win32_Process -Filter
   "Name='node.exe'"`, the one running `next start`, **not** the Express
   `dist\index.js` one — `taskkill //PID <pid> //T //F`, then
   `npm run start` backgrounded, and verify:
   `curl http://localhost:3000/`

   Last is deliberate. `next start` serves the pre-built `.next/`, so a
   frontend built against the new backend shape must not come up before
   the backend that serves it.

8. **Re-enable the health check.**
   `schtasks //change //tn PermaweldHealthCheck //enable`
   Then watch `logs/health_monitor_log.txt` for the next poll and confirm
   it reads "No state change", not an alert-sent line.

## Post-restart check — the award entry, as desk2

Through the real UI, using the dedicated test account. **Steps 1-4 are
read-only** (picking an offer fills the form and writes nothing) and are
safe against the live app. **Step 5 writes a record**, so per CLAUDE.md
it must not touch the live store: run that one against a second instance
(`NEXT_DIST_DIR` + a copied `data/` directory — the setup Phase 1's
Playwright run used on port 3100), never backup-then-restore on the real
`data/`. If a second instance is not set up that evening, stop after
step 4 and report the edit path as unverified rather than testing it on
live data.

1. `server/scripts/adminSetup.ts set-active test_qa true`
2. Sign in as **test_qa** (role `md`; the award form's desk2 behaviour is
   a superset — md can do everything desk2 can here, and `test_qa` has no
   desk2 role. If the check must be done *as desk2 specifically*, say so
   and a dedicated desk2 test account is needed; do not use Mani's).
3. **Awarded → Add Awarded → pick offer `Q-007`.** Expected after this
   change:
   - Category shows **Product** *with* the new note "`Q-007` does not
     record a category — Product is a default here, not a reading."
     (`Q-007` stores no category at all; see the private report.)
   - "3. Product details": Type of Product **empty**, Quantity **empty**,
     Unit **"(not stated)"** — *not* "KG". This is the fix.
   - "3b. Product line items": empty, with the "No line items" hint.
     `Q-007` carries none; nothing can be filled from nothing.
4. **Pick a multi-line service offer** (e.g. `Q-074`, 5 lines) and
   confirm all five lines arrive with their own "Per Valve" units, and
   that the quantities read `8`/`12`/`4` — **not** `8.0`/`12.0`/`4.0`.
5. **Edit** an existing awarded entry, save, and confirm the form stays
   put showing the confirmation with a "Back to list" button (the PUT
   route from `630ba03`, live for the first time).
6. `server/scripts/adminSetup.ts set-active test_qa false`
7. **Confirm it is off**: `server/scripts/adminSetup.ts list-users` shows
   `active=false` for `test_qa`. Do not call the check done until this is
   confirmed.

## Also verify after the restart

- `GET /api/ai/eval-candidates` responds (md-only) — Phase 1's new
  endpoints, live for the first time.
- A PermaBot answer carries the provenance line under it ("source +
  data up to \<date\>"). A greeting carries none, by design.
- `python -c "from agent_core.integrations.audit_log import AuditLog;
  print(AuditLog().verify_chain())"` → `valid: True`. The audit guard
  added today is a *pytest/isolated-store* guard only; the live app's own
  writes are unaffected and must keep landing in the real log.
