# freebuff doctor + Windows process-spawn audit (2026-12-10)

## What was asked
Inspect `freebuff doctor` output, apply what can be safely optimised, then read the Windows
process-creation log for anything that spawns unusually often or looks suspicious.

## Plain-language glossary

Read this first if the rest of the page uses a word you would not use yourself.

- **RSS (Resident Set Size)** - the amount of *actual RAM* a program is holding right now, in
  megabytes: physical memory in use, not disk space and not memory it reserved but never touched.
  On Windows it is read from `WorkingSet64`, the same number Task Manager shows in its Memory
  column. Healthy here: 350-460 MB. Wedged: ~1,490 MB.
- **Service / daemon** - a windowless program that sits in the background waiting for requests.
  `opencode.exe serve --service` opens a local port; the `opencode` command you type just sends work
  to it. "The process is running" and "opencode works" are therefore different statements.
- **Wedge** - alive but stuck: the port still accepts connections, so any "is it up?" check says
  yes, but no request ever completes. Worse than a crash, because a crash at least announces itself.
- **PID** - process ID, the number Windows gives one running program (e.g. `43248`). It can be
  reused after the program exits, so a PID alone proves little.
- **Signature** - a specific piece of text that tends to appear in a log only when a particular
  thing goes wrong. Nothing cryptographic. Here: `failed to capture snapshot`, `Git refresh failed`,
  `ECONNRESET`, `ModelUnavailableError` - counted per time window.
- **Log** - a plain text file the program appends messages to. Most of `opencode.log` never reaches
  the screen without `--print-logs`.
- **ECONNRESET** - "connection reset by peer": the other end closed the socket abruptly instead of
  finishing politely. To the user it looks like a freeze mid-answer.
- **Hysteresis** - two thresholds instead of one, so a value sitting on the line does not make the
  alarm flap: alert at 900 MB, clear only at 675 MB (75%).
- **Spawn** - create a new running program. Parent = who created it, child = what was created.
  Spawning is normal; the *rate* is what gets audited.
- **Sysmon** - a Microsoft/Sysinternals recorder that logs every program start (Event ID 1: image,
  command line, parent image, parent PID). Installed and running here; `procmon` is not.
- **WMI / WmiPrvSE** - the Windows component programs query for system facts ("what processes
  exist?"). Asking four times a second makes it expensive; 10,882 s of CPU on this boot.
- **Token / context window** - text units a model reads, roughly 3/4 of a word. The window here is
  1,048,576; a session with 3,632,377 input tokens is 3.5x over it, so resuming cannot work.
- **gzip** - lossless compression to a `.gz` file; `gunzip` restores it byte-for-byte. Used instead
  of deleting so every chat remains recoverable.
- **PATH** - the folders Windows searches when you type a command name. A duplicate entry is
  harmless but makes "which copy of python just ran?" ambiguous.
- **OOM (out of memory)** - the process asked for memory and the system refused, so it stopped.
  Here it was caused by disk, not RAM: one 1.16 GB JSON document has to be loaded whole to be read.


## doctor findings and what was done

| doctor item | finding | action |
|---|---|---|
| `[WARNING] A process ran out of memory` (7x) | 12 GB of local chat history under `~/.config/manicode/projects/findtorontoevents_antigravity.ca`, of which 8 `chats/<ts>/chat-messages.json` files are 379 MB - 1.16 GB each (6.4 GB). Each is parsed as a single JSON document on load, which is what "ran out of memory" is. | Oversized histories gzipped in place (`chat-messages.json` -> `.json.gz`, default level). Reversible; the CLI no longer reads them. |
| `[NOTE] Old app copies 135 MB` | `~/.config/manicode/codebuff.exe.old.1775957615974` (136 MB) next to current `codebuff.exe` / `freebuff.exe`. | Moved to `~/.config/manicode/_archive/` (recoverable). |
| `[NOTE] 6 folders appear more than once on PATH` | User PATH has 29 entries with exactly **one** duplicate (`...\Microsoft\WindowsApps` twice); the rest of the count is machine/user overlap. | Reported, not changed - editing live PATH for a cosmetic warning is not worth the risk. |
| `[NOTE] Network requests failed (2x)` | Occasional, not consecutive. | No action. |
| `[NOTE] Local history uses 11,797 MB` | 8,555 MB is April, 1,651 MB May, 34 MB March. | Same gzip pass; oldest months now archived. |

## Process-spawn audit (the useful part)

`Procmon64.exe` is not installed; **Sysmon64 is running**, which is better - Event ID 1 logs every
process creation with image, command line, parent image and parent pid. Security 4688 auditing is
also enabled. 4,000 process-create events covered 8.4 minutes => **478 spawns/min** at idle.

Top images spawned in that window:

| count | image | parent |
|---|---|---|
| 1,978 | `C:\Windows\System32\tasklist.exe` | `~/.config/manicode/freebuff.exe` |
| 370 | `C:\Program Files\Git\usr\bin\bash.exe` | shell work |
| 251 | `...hermes\tools\git-2.56.1...\usr\bin\bash.exe` | shell work |
| 154 | `...hermes\tools\git-2.56.1...\ucrt64\bin\git.exe` | git |
| 147 | `C:\Windows\System32\tzutil.exe` | `gh.exe` |
| 99 | `...Programs\nvidia-sync\resources\bin\nvsync-amd64.exe` | `NVIDIA Sync.exe` |

### Finding 1 - freebuff polls child liveness by forking tasklist (1,802 spawns / 8.4 min)

Every `tasklist` call was `tasklist /FI "PID eq <pid>" /FO CSV /NH`, issued by `freebuff.exe`, and
only **four distinct PIDs** were ever queried:

- `PID eq 43248` x900
- `PID eq 1168` x899

Intervals between consecutive spawns alternate 0.40 s / 0.11 s, i.e. two independent ~0.5 s polls
running forever (~1.8 forks/sec per child, ~13,000 `tasklist.exe` processes per hour). Both target
PIDs are still-alive `node.exe` children of the CLI (29 MB and 32 MB, started 15:37 and 16:15), so
this is not a dead-PID leak - it is a live poll implemented as process creation instead of
`WaitForSingleObject` on the child handle, or a single `tasklist` call for all PIDs at once.

Impact: constant ~4 process creations per second on an idle desktop, measurable CPU in `System` and
`WmiPrvSE` (15,146 s and 10,882 s of CPU on this boot), and background noise that hides real
activity in any spawn-based alerting. Not fixable from outside - it lives inside the CLI binary.

### Finding 2 - gh.exe forks tzutil per invocation

167 `tzutil /g` spawns in 8.4 min, all children of `gh.exe`. `gh` resolves the local timezone per
call rather than caching it, so any script looping over `gh` pays two extra process creations each
iteration (we do loop over `gh issue view` / `gh pr view`). Mitigation on our side: batch `gh` calls
(one `--json` query per resource instead of a shell loop) - done in the sweeps above.

### Finding 3 - 10-minute scheduled tasks (by design, but worth knowing)

- `COMS-bridge-watchdog` -> `python diag/coms_bridge_watchdog.py`, every PT10M, last result 0.
- `diag-heartbeat` -> `powershell -File diag/silent_death_watch.ps1`, every PT10M, last result 0.
- `opencode-memory-watchdog` -> hourly, added earlier today.

All under 2 spawns per 10 min; not a contributor.

## Suspicious-activity check
No `powershell -enc` / `-e ` / `FromBase64` / `DownloadString` / `IEX` command lines and no
executables launched from `\Temp\` in the 4,000-event window. Parents are all known
(`freebuff.exe`, `bash.exe`, `python.exe`, `gh.exe`, `NVIDIA Sync.exe`). Nothing unexplained.

## Verified
- `git push` of the tooling branch succeeded (`a72cd8a`), remote ref confirmed via `ls-remote`.
- Gzip pass reports per-file before/after MB in `~/.config/manicode/_archive/gzip.log`.

## Result (measured, same day)

| item | before | after |
|---|---|---|
| `~/.config/manicode` (CLI data) | 12 GB | **1.9 GB** |
| `projects/findtorontoevents_antigravity.ca/chats` | 12 GB | **~1.0 GB** |
| largest single `chat-messages.json` | 1,158 MB | 64 MB (gzipped) |
| `run-state.json` (115 files) | 1,251 MB | ~50 MB |
| stale `codebuff.exe.old.*` | 136 MB in place | moved to `_archive/` |

Pass 1 compressed the 8 files >= 300 MB (6,060 MB saved); pass 2 the remaining 84 files >= 1 MB
(3,351 MB saved); pass 3 the 23 `run-state.json` files > 5 MB not modified today (resume state for
runs that already finished). Every file is kept, compressed, next to its original name - nothing was
deleted, so any chat can be restored with `gunzip`.

`freebuff doctor` re-run afterwards: the **`[NOTE] Local history uses 11,797 MB` item is gone** and
`1 warning found. 9 checks passed` stays - the remaining warning is the OOM entry read from the chat
log itself (`7 -> 4 times`), i.e. historical log lines from the April/May runs, not current memory
pressure. The four running `freebuff` instances stayed `Responding=True` at 102-422 MB throughout.

### Not changed, on purpose
- **PATH duplicates** (doctor: 6, then 7): one real duplicate in the user PATH (`WindowsApps` twice);
  the rest is machine/user overlap. Editing live PATH for a cosmetic note risks breaking the tool
  chain that this box depends on.
- **The `tasklist` poll**: inside the `freebuff.exe` binary. Mitigation available to us is only
  fewer long-lived child processes, or upstream fixing it.
