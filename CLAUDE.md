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

## PermaBot — run the golden eval after every change

Owner instruction, 2026-12-06: the PermaBot golden eval "must pass 100%
before you report done. Run after every change."

```
python -m agent_core.analytics_store.eval_runner     # prints N/N passed
python -m pytest tests/test_permabot_ask_anything.py -q
```

It is hermetic (no network, no Claude call, no live service, no writes)
and takes a few seconds. Expected values are **computed at run time** from
the analytics store, so it does not go stale after a Tally sync — unlike
`tests/test_phase_v3_golden_eval.py`, the older hardcoded set, whose
remaining failures are known and pre-existing.

Anything that touches the data layer needs a store rebuild first, or the
new columns simply will not exist:

```
python -c "from agent_core.analytics_store.build import rebuild_analytics_store; print(rebuild_analytics_store()['status'])"
python scripts/generate_permabot_data_dictionary.py   # if views/columns changed
```

The data dictionary has ONE source — the view definitions in
`agent_core/analytics_store/ask_views.py`. That same text is injected into
the model's system prompt, so never hand-edit
`reference/PERMABOT_DATA_DICTIONARY.md`; edit the views and regenerate.
See `reference/PERMABOT_ACCURACY_REPORT.md` for what the eval does and
does not prove.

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

## Reports and screenshots with real customer data go to `private_docs/`

Owner instruction, 2026-12-14. The GitHub remote is **private** (confirmed
by the owner in repo Settings — an earlier status report claimed "public"
and was wrong), but `reference/` is still committed and pushed, so
anything written there leaves this machine.

**Any report, screenshot, or generated document that contains real
customer or supplier NAMES or AMOUNTS goes to `private_docs/`** (already
gitignored, line 75), **not `reference/`.** Screenshots specifically go to
`private_docs/screenshots/`, never `reference/screenshots/`.

What may stay in `reference/`: design notes, plans, architecture, data
dictionaries, method descriptions, and test/eval documentation — as long
as the figures in them are synthetic or aggregate-only. A single real
party name or a real rupee figure moves the whole document to
`private_docs/`.

**Do not rewrite git history to enforce this retroactively** (owner
instruction, same date). Documents already committed to `reference/` stay
where they are; this rule applies to everything written from now on. When
a new report would naturally extend an existing `reference/` document that
already carries real figures, write the new material to `private_docs/`
and leave a pointer in the old one rather than moving or rewriting it.

## Nothing that can write to the real `data/` directory may be run

Owner instruction, 2026-12-14, after a test run put ten entries into the
permanent audit log. **Permanent rule, no exceptions:**

**Never run a test, a mutation test, or a script that is capable of
writing to the real `data/` directory.** Not "run it carefully", not
"run it and clean up afterwards", not "run it because the guard should
stop it" — capability is the thing being banned, not intent.

Two requirements, and a run needs **both**:

1. **It must operate on a temporary copy of `data/`**, never the real
   one. Use `PortalPaths.under(tmp)` for the portal stores (it now
   redirects the audit log too), the equivalent env-var override for any
   other store, or a copied/seeded `data/` directory for a whole second
   app instance. If a store has no override, add one before running
   anything against it — do not run it "just this once".
2. **It must verify the real audit log is byte-identical, before and
   after.** Fingerprint `data/audit_log/audit_log.jsonl` with sha256 at
   the start and assert it is unchanged at the end, as a teardown that
   fails loudly — not as a glance at a line count afterwards.
   `tests/test_audit_log_isolation.py`'s `_RealLogUntouched` base class
   is the pattern to copy. The log is append-only and hash-chained, so a
   wrong entry can only ever be corrected, never removed.

**If a test cannot be made safe this way, SKIP IT AND SAY SO.** Do not
run it and report the result; do not run it with extra care; do not run
it because a guard exists. Skip it, name it in the report, and let the
owner decide. A test whose *failure mode* is a real write — the obvious
example being a test that a write to the real log is refused — is
exactly this case: assert on the refusal **reason** (a pure read, e.g.
`AuditLog(...)._blocked_reason()`) rather than calling `append()` and
trusting the refusal.

### Why this is stricter than it sounds

The 2026-12-14 incident was not carelessness. The run used
`PortalPaths.under(tmpdir)`, which genuinely isolated every record
store, and `data/awarded.json` ended with zero test records. The audit
log was a separate global that `under()` did not redirect. Then the
mutation test of the *new* guard — correct practice, a guard nobody has
seen fail is not known to work — ran the deliberately broken version,
whose failure mode is precisely the write it was built to prevent. Seven
more entries followed because the stand-in used to make that mutation
safe also made the genuine path look like an ordinary directory.

Every one of those steps was individually reasonable. That is the point:
reasoning about why a particular run is safe is what keeps failing, so
the rule is about capability instead. Seq 483-485 and 486-496 in
`data/audit_log/audit_log.jsonl` are the record.

### This does not restrict reads

Reading the real stores is fine and often necessary — verifying the
chain, fingerprinting the log, checking a record's real shape before
writing a fixture that copies it. `offer_options(DEFAULT_PATHS)` and
`AuditLog().verify_chain()` write nothing. The ban is on write
capability, not on looking.
