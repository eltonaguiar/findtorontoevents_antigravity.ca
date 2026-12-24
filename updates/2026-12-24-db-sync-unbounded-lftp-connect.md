# db-sync: bound every FTP connect so a dead mirror host costs seconds, not the whole job

**Date:** 2026-12-24
**Workflow:** `.github/workflows/db-sync-to-mirror.yml`
**Card:** `Home-92`
**Related:** PR #2692 (`bc5ca255`, mod_security 412 rate block)

## What was broken

Nothing in the workflow bounded an `lftp` network operation. lftp's default TCP
connect has no timeout of its own: against a host that **blackholes SYN** (packets
dropped, so no RST ever fails the connect) it sits in `SYN-SENT` until something
else kills it — and the only something else is the job's own
`timeout-minutes: 90`.

Run **51662400648** (job `159694596357`, head `bc5ca255`, started
2026-12-24T20:34:38Z) demonstrated the cost:

* The mirror host `torontoevent.net` (`132.148.176.163`) stopped answering.
  Verified independently at 20:50–20:56Z:
  * from `gx10` (192.168.2.52): ports 21, 80, 443, 22 to `132.148.176.163`
    all `timeout 6` → no connect;
  * from the operator workstation: `connect()` to 21/80/443 all
    `TimeoutError` at 8 s; `curl https://torontoevent.net/` → `000` after 20 s;
  * from a third-party fetcher (not on this network): origin returns `522`.
* The job hung in step **`Deploy import runner to torontoevent.net`** (step index
  4 of 12) inside `lftp -f /tmp/lftp_dst_deploy.script` — pid 2141287, `ss`
  showing `SYN-SENT … 132.148.176.163:21`, `wchan`
  `poll_schedule_timeout`. Last `Step result` line in the runner's own
  `Worker_20261224-203439-utc.log` was 20:34:43Z; 20 minutes later the log held
  only websocket pings and the UI still said `IN_PROGRESS`.
* A second orphan of the same shape existed from an earlier run: pid 2015514
  under `runner-c` (`/tmp/lftp_dst_deploy.script`, 32 min elapsed). Two of the
  four gx10 runner slots were parked on a dead host.

Order matters here: the mirror deploy is **step 6 of 12, before the export**.
So while the host was dead the run could not have exported a single database —
it burned the budget and produced no diagnostic that named the host.

## What changed

Every `lftp` invocation is now bounded twice — per socket, and per invocation.

| Call site | Bound added |
|---|---|
| `lftp_src_deploy` (50webs origin) | `net:timeout 20`, `net:max-retries 1`, `timeout 300 lftp` |
| `lftp_dst_deploy` (torontoevent.net mirror) | `net:timeout 20`, `net:max-retries 1`, `timeout 300 lftp` |
| `lftp_upload_dumps` (mirror, bulk `mput`) | `net:timeout 30`, `net:max-retries 2`, `timeout 900 lftp` |
| `lftp_src_clean`, `lftp_src_clean_alt`, `lftp_dst_clean` (always-cleanup) | `net:timeout 20`, `net:max-retries 1`, `timeout 180 lftp` |
| inline heal redeploy (Python-built script, `_heal_export_script`) | `net:timeout 20`, `net:max-retries 1` (its `subprocess.run(timeout=120)` already bounded the invocation) |

`net:reconnect-interval-base`/`-max` are set alongside so the bounded retries do
not hammer a flapping host.

Two message/control-flow fixes ride with it:

1. **The mirror deploy now distinguishes a dead host from a bad secret.** The
   previous text sent the reader to `FTPGODADDYUSER`/`FTPGODADDYPASS` on any
   failure; run 51662400648 produced no FTP reply at all, so that advice chased
   a credential that was never used. The message now says an empty/`Could not
   connect`/timeout transcript means the **host** is unreachable, names port 21,
   and states nothing was exported.
2. **The dump upload is now checked.** It previously ran `lftp -f …` bare, so a
   failed `mput` let the import step read whatever `/tmp/db_sync` already held on
   the reused runner and report success against stale dumps. It now exits 1 with
   a named reason and leaves the mirror unchanged.

## Verification

New test file `tests/test_db_sync_lftp_network_budget.py` (12 tests: 6
parametrised over the generated lftp scripts plus 6 behavioural assertions).

* **Discriminator** — with the workflow file reverted to `origin/main`'s text and
  the same tests run: **10 failed, 1 passed**. The single pass is the
  guard-the-guard assertion (the heredocs still exist); every bound assertion
  fails on pre-fix text.
* On the branch: `python -m pytest tests/test_db_sync_lftp_network_budget.py
  tests/test_db_sync_ftp_credential_pairing.py tests/test_db_sync_export_budget.py
  tests/test_db_sync_export_heal.py tests/test_db_export_runner_modes.py -q`
  → **44 passed, 6 skipped** (skips are the pre-existing no-php runner cases).
* One pre-existing assertion needed widening:
  `tests/test_db_sync_ftp_credential_pairing.py` matched the literal
  `"if ! lftp -f"`, which no longer matches `if ! timeout 300 lftp -f`. Changed to
  a regex that still pins the intent (the failure is caught explicitly).
* `actionlint -no-color -shellcheck= .github/workflows/db-sync-to-mirror.yml`
  → rc 0.
* `yaml.safe_load` on the workflow → ok.
* `python -m pytest tests/test_action_pin_baseline.py tests/test_workflow_lint_gate.py -q`
  → **22 passed**.

## Not fixed here

The mirror outage itself is external (host down, no route). An 8/8 export proof
still requires the host to answer on port 21, because the mirror deploy is a
precondition of the export step. What this change guarantees is that the next
attempt fails in ≤300 s with an `::error::` naming the unreachable host, instead
of consuming the 90-minute job budget silently.
