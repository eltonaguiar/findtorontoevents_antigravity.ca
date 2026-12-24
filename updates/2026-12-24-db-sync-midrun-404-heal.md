# DB sync: heal a mid-run 404 by re-uploading the export script

Run [`51650070462`](https://github.com/eltonaguiar/findtorontoevents_antigravity/actions/runs/51650070462)
(2026-12-24) ended `6/8 databases exported cleanly`. Two databases were reported
broken, and the reason for both was the same: **the deployed export script
disappeared from the `.ca` docroot while the run was using it.**

## What the log shows

Per-step times from the runner's own `_diag` log, `~/gx10-runner-3/_diag/Worker_20261224-190910-utc.log`:

| Step | Time |
|---|---|
| Reset | 19:09:11 |
| Checkout | 19:09:12 |
| Recover export runner | 19:09:13 |
| Install tooling | 19:09:14 |
| Deploy export script | 19:09:15 |
| Deploy import script | 19:09:15 |
| Preflight | 19:09:17 |
| Verify (`ping=true`) | 19:09:17 |
| **Export** | **19:09:18 → 19:26:28** (1031 s) |
| Upload | 19:09:28 (finish 19:09:28+upload) |
| Import | 19:09:35 |
| Cleanup (writes the 404 stub, then `rm`) | 19:28:20 |
| Summary | 19:28:24 |

Inside the export window the host changed behaviour:

- up to **19:22:14Z** the endpoint answered 200 and tables came back;
- **~19:22:14Z – 19:24:26Z** it answered **500** (the retry ladder absorbed this — designed behaviour, unchanged by this patch);
- from **19:24:26Z** it answered **404**, with a **992-byte `text/html; charset=utf-8`** body: Apache's own `Object not found!` page.

That body is the decisive evidence. A PHP 404 stub would return whatever the
script printed; this is the static page the web server serves for a path that
does not exist. Live probes confirmed the signature — `GET` on
`/__omp_probe_nonexistent_9f3a.php`, `/__omp_probe_nonexistent_9f3a.html` and
`/db_export_tmp.php` all return 404, 992 bytes, `text/html`. So the file was
**gone**, not refusing.

## What the run did with that

| Database | Outcome |
|---|---|
| events, favcreators, memecoin, news, sportsbet | exported before the drop, dumped |
| `deals` | empty by design — no dump file expected, counted as exported |
| `stocks` | dumped 79 tables before the drop; its deferred re-run then hit the 404, so the **no-shrink guard kept the 79-table dump** instead of replacing it with nothing (33,875,976 B, born 19:26:22) |
| `tvmoviestrailers` | **lost entirely** — it never got an earlier dump to fall back on |

Host state at the end, `/tmp/db_sync_status.json` (823 B):

```json
{"exported": 6, "total": 8,
 "errors": ["ejaguiar1_stocks: … table list failed: HTTP Error 404: Not Found <- <xml Object not found!>",
            "ejaguiar1_tvmoviestrailers: … table list failed: HTTP Error 404: Not Found <- <xml Object not found!>"]}
```

## Who removed the file: nobody in this repo, on this host

Checked, and each one ruled out with evidence:

- **This workflow's own Cleanup** runs after Import, at 19:28:20 — 112 s after the export step ended. It is not the clobberer.
- **`--delete`** appears twice repo-wide, both in `kimi-feb172026-live.yml` (`:363`, `:386`) and both scoped to the `KIMI_FEB172026` docroot. `grep -rn "\.delete(\|DELE \|--delete\|rmdir(" .github/workflows` excluding that file finds nothing.
- **Stub writers:** only this workflow writes the `<?php http_response_code(404); exit;` stub. `ops-ftp-names.yml:55` and `ops-ftp-php-test.yml:57` do `rm -f db_export_tmp.php`, but neither ran that day.
- **Every runner on gx10** in the 19:xx window was censused (`~/gx10-runner-3`, `~/gx10-runner-4`, `~/runner-b`, `~/runner-c/_diag`). The only db-sync worker was ours. The one job whose `.ca` FTP deploy overlaps the drop is `torontoevent-deploy-riseoftheclaw.yml`, and its FTP phase **starts at 19:26:27** — one second *after* our export finished — and it uses allow-listed `storbinary("STOR …")` calls only. `claudes-test-portfolios` (19:21:38) has no FTP at all.

Conclusion: **the clobberer is outside this repository's workflows and outside this host's runner farm.** Something else that can write the `.ca` docroot (cPanel UI, another host, a hosting-side job) removed it. That is not something a workflow change can prevent, so the export step stops depending on it staying put.

## The fix

`deploy-export-runner` already downloads the exact bytes it uploads to
`/tmp/export_runner.php`. The export step now keeps those bytes reachable and can
put them back:

- The export step's `env:` gains `FTP_HOST`, `FTP_USER: secrets.FTP_USERNAME_50WEBS`,
  `FTP_PASS: secrets.FTP_PASSWORD_50WEBS` — the same pairing the Deploy step uses.
  (`FTP_USER`/`FTP_PASS` as a pair belong to `FTP_SERVER`, which answers 530 against this host — run `46796945037`.)
- `_heal(reason)` uploads `/tmp/export_runner.php` with `lftp` in a 0600 script that is
  **unlinked in a `finally`** (it carries the password), then polls `?db=__ping__`
  until `ping: true`.
- The trigger is narrow: **only a 404 on the table LIST** (`if listing is None and
  getattr(err, 'code', None) == 404`). A 5xx keeps the existing `PAUSES` ladder —
  re-uploading a file the host already has cannot fix a host refusing to run PHP.
- After a successful heal the export re-issues that one listing and continues in the
  same run, so the database exports instead of being deferred.
- Single-flight under `threading.Lock`, so the second worker thread waits for the
  in-progress heal rather than uploading concurrently.
- Bounded: `EXPORT_HEAL_MAX` (default 3) counts **attempts, not successes** — an upload
  that lands while the host never serves the file again must still spend the cap, or a
  permanently dead docroot becomes an upload loop. Plus a `EXPORT_HEAL_COOLDOWN_S`
  (default 60) floor between attempts, and `EXPORT_HEAL_ENABLED=0` (add it to the step
  env to disable healing entirely) for a host that must not be written.

On this exact run the heal would have restored the script at 19:24:26 and let
`stocks`' deferred re-run and `tvmoviestrailers` finish normally.

## What this does not cover

- **A 404 on a table request stays terminal for that database.** If `?list_tables=1`
  answers, the script is running and the host is telling the truth about which tables
  exist; a missing table is a schema fact, not a deployment accident, and re-uploading
  would not change it. The heal is deliberately scoped to the listing call.
- **The clobberer is still unidentified.** This patch removes the *dependency*, not the
  cause. If it recurs, the runner `_diag` logs plus the host `mtime` of
  `db_export_tmp.php` are the evidence to collect: whoever writes that path leaves a
  timestamp there.
- **It does not touch** `_pass` / `_probe` / `_defer` / the `PAUSES` ladder. Those
  already behaved correctly on this run (the 5xx stretch was survived, and the
  no-shrink guard saved the 79-table stock dump).

## Verification

- `python -m pytest tests/test_db_sync_export_heal.py -q` → **7 passed**. The tests run
  the workflow's real Python block against a stubbed `urlopen` and a stubbed `lftp`, and
  cover: the three FTP secrets being present in the step env; the hook gating on 404
  only; a LIST 404 redeploying once and the database still exporting (`8/8`); a docroot
  that dies mid-run being healed once with the queue finishing `8/8`; a 5xx never
  redeploying; the attempt cap holding when the host never serves the file again; and
  `EXPORT_HEAL_ENABLED=0` restoring the old behaviour.
- Regression set around the step, with `tests/test_db_sync_export_budget.py` taken at
  `origin/main`:
  `python -m pytest tests/test_db_sync_export_heal.py tests/test_db_sync_export_budget.py tests/test_db_export_runner_modes.py tests/test_db_sync_ftp_credential_pairing.py tests/test_db_sync_import_failfast.py tests/test_db_sync_verify_retry.py tests/test_deploy_health_watchdog.py -q`
  → **74 passed, 6 skipped** (the 6 skips are the PHP-runner tests, no `php` on this box).
- `.github/workflows/db-sync-to-mirror.yml` parses with `yaml.safe_load`, and its export
  heredoc extracts, dedents and compiles (1150 lines) — the same extraction the workflow
  itself runs.
