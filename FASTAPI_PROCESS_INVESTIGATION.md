# FastAPI Two-Process Investigation

**Status: READ-ONLY INVESTIGATION. No process was killed, no scheduled task
was registered, no software was installed, no configuration was changed,
and no service was restarted while producing this document.** One
independent, disposable, unrelated throwaway command (`python -c
"import time; time.sleep(6)"`) was run to confirm a general mechanism — it
touched no real service and exited on its own 6 seconds later, confirmed
exited before this document was finished.

## Why this investigation exists

During the Production Finalization Plan's Step 3 pre-check, I identified
two `python.exe` processes both apparently associated with the FastAPI
service and concluded — incorrectly — that the one not holding the
`:8000` listening socket was a harmless stray, safe to terminate
independently. Stopping it took the real, serving FastAPI process down
with it, causing a real outage (since recovered, confirmed healthy, and
reported separately). This document finds the actual cause, with
evidence, so the same mistake is not repeated during Step 3's real
implementation.

## 1. The parent-child relationship, with reliable evidence

**`Get-CimInstance`/`Get-WmiObject` (WMI) do not work in this session** —
every WMI-based query, even a trivial one for `explorer.exe`, returned
empty with exit code 0 (no error, just no data). This is a sandbox
restriction on WMI access in this environment, not a problem specific to
these two processes — confirmed by testing WMI against an unrelated,
definitely-running process first. **Do not trust an "empty result" from
any `Get-CimInstance`/`Get-WmiObject`/`wmic` query in this environment as
proof of absence** — it may just mean the query itself didn't run. This
is worth flagging for any future investigation in this same environment.

Two methods that **do** work reliably here, used in combination:

**Performance Counters (PDH — a different Windows subsystem from WMI):**
```
Get-Counter '\Process(python*)\ID Process','\Process(python*)\Creating Process ID'
```
Result:
| Instance | ID Process (its own PID) | Creating Process ID (its parent's PID) |
|---|---|---|
| `python#1` | **21692** | **22568** |
| `python` | **22568** | 28272 (outside the two processes in question — the shell that launched it) |

**`.NET` `Process.Path` (via `Get-Process`, no WMI involved):**
```
Get-Process -Id 21692,22568 | Select-Object Id,Path
```
Result:
| PID | Path |
|---|---|
| 21692 | `C:\Users\rajpu\AppData\Local\Python\pythoncore-3.14-64\python.exe` |
| 22568 | `C:\Users\rajpu\Desktop\permaweld_ai\.venv\Scripts\python.exe` |

These two independent methods agree and triangulate the same conclusion:

```
28272 (the shell/command that launched it — outside this investigation's scope)
  └─ 22568  .venv\Scripts\python.exe              (parent — the venv's own launcher)
       └─ 21692  pythoncore-3.14-64\python.exe    (child — the real interpreter)
```

`tasklist /v` corroborates this from a third angle: PID 22568 shows
3,584 K memory and 0:00:00 CPU time (essentially idle — consistent with a
thin process doing nothing but waiting), while PID 21692 shows
42,168 K memory and 0:00:07 CPU time (consistent with the process doing
all the real work — importing FastAPI/`agent_core`, binding the socket,
serving requests). `netstat`/`Get-NetTCPConnection` independently confirms
only PID 21692 ever holds the `:8000` listening socket.

## 2. The actual mechanism — not Uvicorn, not this application's code

**Ruled out: Uvicorn's own `--reload`/`--workers` multiprocessing.**
Uvicorn (installed version `0.52.1`, confirmed via `python -m uvicorn
--version`) has a genuine subprocess-spawning code path
(`uvicorn/_subprocess.py`, built on `multiprocessing`), but reading
`uvicorn/main.py` directly shows it is only reached here:
```python
if config.should_reload:
    ChangeReload(...).run()
elif config.workers > 1:
    Multiprocess(...).run()
else:
    server.run()          # <- this is the branch actually taken
```
`config.should_reload` requires `--reload` (not passed — confirmed via
the real startup command and `ps`/process inspection, no `--reload` flag
anywhere). `config.workers` defaults to `1` unless `--workers` is passed
or the `WEB_CONCURRENCY` environment variable is set — neither is true
here (confirmed: `env | grep WEB_CONCURRENCY` empty, `.env` has no such
key, `uvicorn/config.py:352-353` is the exact line that would read it).
**With both conditions false, Uvicorn takes the plain `server.run()`
branch — no subprocess, no multiprocessing, by Uvicorn's own code.** This
fully rules out Uvicorn as the source of the second process.

**Ruled out: application-level multiprocessing/subprocess usage.** A
full-text search of `fastapi_service/` and `agent_core/` for
`multiprocessing`, `subprocess.`, `Popen`, `.start()`-style process
spawning, and file-watcher libraries (`watchfiles`/`watchgod`) found
**zero matches**. `chromadb` (the one installed dependency, per
`requirements.txt`, that is commonly associated with background
multiprocessing/telemetry) is installed but **never imported or used
anywhere in the running application** — also zero matches.

**Confirmed cause: Python's own `venv` launcher-stub redirection on
Windows, unrelated to Uvicorn or this application.**
`.venv\Scripts\python.exe` is **255,200 bytes** (~249 KB) — far too small
to be a real CPython interpreter binary (which is several MB). This is
the known, documented size range for Python's lightweight Windows venv
launcher stub. `.venv\pyvenv.cfg` confirms the venv's real interpreter
lives elsewhere:
```
home = C:\Users\rajpu\AppData\Local\Python\pythoncore-3.14-64
executable = C:\Users\rajpu\AppData\Local\Python\pythoncore-3.14-64\python.exe
```
Windows has no POSIX-style `exec()` that replaces a running process's
image in place — a launcher stub's only option is to `CreateProcess` the
real interpreter as a **child** and then wait for it, relaying its exit
code. That is exactly the parent/child pair observed: the stub (22568)
launches the real interpreter (21692) as its child, then sits nearly idle
for the lifetime of the real process.

**Independent confirmation, general mechanism (not FastAPI-specific):** a
single, disposable, completely unrelated command —
`.venv/Scripts/python.exe -c "import time; time.sleep(6)"` — produced the
**exact same stub+child pair** (a fresh `.venv\Scripts\python.exe` PID
parenting a fresh `pythoncore-3.14-64\python.exe` PID), then both exited
cleanly on their own 6 seconds later with no residue. This proves the
two-process pattern is a general property of invoking
`.venv\Scripts\python.exe` in this environment at all — true for any
command, not specific to Uvicorn, FastAPI, or this application's code.

## 3. Are both processes required? What happens if either exits?

**Yes — functionally, the pair must be treated as one unit.**

- The **child** (the `pythoncore-3.14-64\python.exe` PID — currently
  `21692`) does 100% of the real work: it holds the FastAPI/Uvicorn
  process, binds `:8000`, and serves every request. If it exits or
  crashes on its own, the service is down, full stop — the parent stub
  has no serving capability of its own to fall back on.
- The **parent** (the `.venv\Scripts\python.exe` PID — currently `22568`)
  does no serving work itself, but **this investigation's own real-world
  incident is direct, first-hand evidence that killing it takes the child
  down too** — not a theory, an observed fact from the actual outage.
  The most likely mechanism (consistent with Python's own documented
  design intent for this launcher, though not independently re-confirmed
  via a handle/Job-Object-level inspection in this read-only pass — see
  the Limitations section below) is a Windows Job Object relationship
  the launcher establishes specifically so that an abnormal end to the
  stub doesn't leave the real interpreter orphaned. Whatever the exact
  OS-level primitive, the **empirical result is unambiguous**: they share
  a lifetime, at least in the parent-dies-first direction.
- The reverse direction (child dies first, independent of the parent) was
  **not** tested here (doing so would mean deliberately killing the real,
  live, serving process again — exactly what this investigation exists to
  avoid repeating). Reasoning from the stub's own purpose (wait for the
  child, relay its exit code) strongly suggests the stub would also exit
  shortly after the child does, but this is inference, not an observed
  fact — flagged explicitly rather than overstated.

## 4. Limitations — stated plainly

- **Open handles were not inspected.** Doing so reliably would need a
  tool like Sysinternals `handle.exe`, which is not installed in this
  environment, or a `NtQuerySystemInformation`-level P/Invoke, which
  this investigation did not attempt (it would add real new surface —
  compiling/loading native code — for a question the other evidence
  already answers with high confidence).
- **The exact OS primitive linking the two processes' lifetimes** (Job
  Object vs. some other mechanism) was not independently confirmed at
  the kernel-object level — the conclusion that they're linked rests on
  (a) the real, observed outage, (b) the parent/child relationship from
  Performance Counters, and (c) the well-documented general purpose of
  Python's venv launcher stub, not on a direct inspection of a Job Object
  handle. This is a reasonable, evidence-backed inference, not a
  100%-certain mechanism-level proof — stated here so it isn't mistaken
  for one.
- **The child-dies-first direction was not tested**, for the reason
  stated in §3.

## 5. Recommended safe process-supervision strategy

Treat this pair as a **single logical service unit**, keyed off whichever
PID is the one **directly launched** by the supervisor (Task Scheduler,
or NSSM/a real Windows Service later) — that will be a fresh instance of
the `.venv\Scripts\python.exe` **stub**, which will itself spawn its own
child interpreter the moment it runs, exactly as observed above.

Concretely, for `PRODUCTION_FINALIZATION_PLAN.md` §4 (Process Supervisor):

1. **Never identify "the process to act on" by port ownership alone.**
   This single assumption caused the real outage. Port ownership tells
   you which process is *serving*, not which one is *safe to stop
   independently of the other*.
2. **Stop/restart only via the top-level handle the supervisor itself
   holds** — Task Scheduler's own "End Task" action on the registered
   task (which Windows applies to the process it directly started, i.e.
   the stub, and should cascade correctly to its child precisely because
   of the same parent-child relationship that caused the original
   incident — the same mechanism that makes an *accidental* kill
   dangerous makes a *deliberate, supervisor-initiated* stop/restart
   clean and complete), or (later, Phase B) the Windows Service's own
   `net stop`/`sc stop` on the service NSSM manages. Never manually
   `Stop-Process` an inner child PID discovered by inspection.
3. **If a script ever needs to terminate this specific process tree
   directly** (e.g. a future health-check remediation action), use a
   tree-kill (`taskkill /PID <stub-PID> /T /F`) against the **stub's**
   PID specifically, not the child's — never the reverse, and never just
   the child alone believing the stub is a redundant leftover.
4. **Optional, lower-risk long-term refinement (not required, not done
   here, worth a deliberate future decision):** invoke Uvicorn via the
   real base interpreter directly
   (`C:\Users\rajpu\AppData\Local\Python\pythoncore-3.14-64\python.exe`,
   with the venv's `Lib\site-packages` on `PYTHONPATH` or via the venv's
   own `activate` step first) instead of through
   `.venv\Scripts\python.exe`'s launcher stub. This would collapse the
   pair back into a single process with nothing left to misidentify —
   but it changes the already-working, already-documented startup
   command in `docs/PRODUCTION_RUNBOOK.md` and `setup_backup_scheduler.bat`-
   style scripts, so it should be a deliberate choice made when Step 3 is
   actually implemented, not something silently swapped in here.
5. Whichever approach is chosen, **verify the chosen stop/restart method
   against a throwaway instance first** (the same safe pattern already
   used elsewhere in this remediation — a scratch-port FastAPI instance,
   never the live one) before relying on it against the real service.

## 6. Bottom line

The two-process appearance is a **Python venv-launcher artifact on
Windows, confirmed general and reproducible, unrelated to Uvicorn or this
application's code** — not a stray/duplicate/crashed process, and not
evidence of a configuration problem to "fix." Both processes are required
for the service to keep running, and they must be treated as a single
unit by any process-supervision mechanism going forward. The safest next
step is to implement Step 3's Scheduled Task (per
`PRODUCTION_FINALIZATION_PLAN.md` §4.3) so that **Task Scheduler's own
action is the only thing that ever directly launches or stops this
process tree**, removing the need for anyone (human or agent) to
manually identify "the right PID" by inspection ever again.
