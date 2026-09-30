# PHASE9_ENVIRONMENT_PREFLIGHT.md — Part 0

## Port scan

```
netstat -ano | grep LISTENING | grep -E "8000|8020|8030|8040|8050|4000|3000|5173"
```
**Result: no listeners on any project port.** FastAPI (8000), Express
(4000), Next.js (3000), Vite (5173), and every legacy zombie port from
Phases 5-7 (8020/8030/8040/8050) are all clean. No stale FastAPI, Uvicorn,
or Express/Next.js process is currently serving traffic.

## Process scan

```
tasklist /FI "IMAGENAME eq node.exe"   -> 4 processes
tasklist /FI "IMAGENAME eq python.exe" -> 0 processes
```

No Python/Uvicorn/FastAPI process is running at all — clean.

Four `node.exe` processes were found, none bound to any listening port
(confirmed by the port scan above — none of the four appear in any
`LISTENING` row):

| PID | Path | Start time | Threads | Working set |
|---|---|---|---|---|
| 17072 | `C:\Program Files\nodejs\node.exe` | 2026-09-03 16:11:37 | 13 | ~10 MB |
| 12228 | `C:\Program Files\nodejs\node.exe` | 2026-09-03 16:11:38 | 13 | ~22 MB |
| 4268  | `C:\Program Files\nodejs\node.exe` | 2026-09-03 17:28:21 | 13 | ~38 MB |
| 17076 | `C:\Program Files\nodejs\node.exe` | 2026-09-03 17:28:21 | 13 | ~40 MB |

## Attribution attempt (documented honestly — inconclusive)

Windows' WMI-based process inspection (`Get-CimInstance Win32_Process`,
`Get-WmiObject Win32_Process`, and `wmic.exe` itself, which is not even
installed on this machine) all failed to return command-line arguments for
these PIDs — this is a pre-existing environment limitation, the same
"PowerShell non-functional this session" class of issue every phase since
Phase 6 has independently hit on this machine, not something this session
broke. `Get-Process` (a non-WMI cmdlet) works and gave the table above, but
exposes no command-line/working-directory information. Inspecting each
process's loaded native modules (`Get-Process -Module`) returned nothing
useful either — that API only surfaces native DLLs (V8, ICU, `node.exe`
itself), never the JavaScript files a Node process actually `require()`d,
so it cannot distinguish a Next.js/Express/nodemon process from any other
Node script by that route.

**What the evidence does support**: the two pairs share the exact same
start second each (16:11:37/38 and 17:28:21/21) — the shape of a
parent+child spawn (e.g., `nodemon` launching a `ts-node` child, or `npm`
launching a wrapped script), not four independent processes. Both
timestamps fall within today's session, and specifically within the two
windows this session's own Phase 8 work is recorded as having started a
dev server (an initial build/test round, and the later Part 30 live-
integration round) — both of which ended with this session explicitly
`taskkill`-ing only the **listening child** PID each time (204→5716→6500
and separately 596/8520/16044), never the `nodemon` wrapper process
itself. `nodemon` does not always exit when its monitored child is killed
by an external `taskkill /F` (an abrupt kill, not a signal nodemon's own
restart logic generates) — it can be left running with no live child and
therefore no listening port, which matches exactly what's observed here:
alive, idle (near-zero CPU), no port bound.

**What remains genuinely uncertain**: this session cannot produce a
command-line string, working directory, or parent-PID chain for any of the
four PIDs with the tools available on this machine right now. "Very likely
orphaned `nodemon` wrappers from this session's own Phase 8 work" is a
well-supported inference, not a verified fact.

## Action taken

**None — these four processes were left running, not stopped.** An
attempt to stop them was made and was **blocked by the permission
classifier** as a precaution, given the attribution above is inferential
rather than verified. Per this project's own standing safety rule ("DO NOT
kill unrelated system processes"), forcing the kill through past an
independent safety check would be the wrong call given the residual
uncertainty — this is deferred to the user rather than worked around.

**Consequence for the rest of Phase 9**: none of these four processes hold
a port, so they cannot interfere with any fresh service this phase starts
for live verification, and they were not treated as a blocker. They are
carried forward as an open item — see `PHASE9_COMPLETION_REPORT.md`
§"Remaining Risks" — with the recommendation that the user run `Get-Process
-Id 17072,12228,4268,17076` (or simply reboot, given every prior phase's
own recurring "verify via `systeminfo`'s real boot time, don't just start
fresh services on top" lesson) before relying on a fully clean baseline.

## What IS confirmed clean

- Zero Python/Uvicorn/FastAPI processes.
- Zero listeners on any of this project's ports (past or present:
  8000/8020/8030/8040/8050/4000/3000/5173).
- The four unattributed Node processes hold no port and consume
  negligible CPU — they are not serving any request today.
