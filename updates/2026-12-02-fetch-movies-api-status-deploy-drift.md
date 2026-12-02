# fetch-movies-v3: the row-count oracle was shipped by neither deploy workflow

**Date:** 2026-12-02
**Workflow:** `.github/workflows/fetch-movies-v3.yml` (`Refresh Movies Databases (50webs + GoDaddy)`)
**Failing run:** `46598167388` / job `142507035193` / step 4, exit code 1, head `c755a015c1cc`
**Full evidence:** `reports/GHA_FETCH_MOVIES_500_2026-12-02.md`

## What was broken

The nightly movies refresh failed **five consecutive times** (2026-11-27 through 2026-12-01; last success `45777478347` at 2026-11-26T07:43:44Z). Its very first request returns HTTP 500 on **both** hosts, 174 bytes:

```json
{"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)"}
```

`tools/run_movies_refresh.py` calls that endpoint **twice per host** -- once for a pre-refresh `total_records` baseline, once to reconcile the post-refresh count -- and `main()` returns `int(failed)`, so a 500 there is an immediate exit 1.

Three measurements localized the fault.

**1. The credentials are fine.** `api/get-movies.php` runs on the same server, resolves through the same `api/db-config.php` -> `getDbConnection()` path, and returns `{"success":true,"count":5104,...}`. It also `require_once`s `api/tmdb-ratings.php`, whose `trailers.is_active` query proves the schema is live. The `[1045]` cannot be coming from `db-config.php`.

**2. The deployed file is an older build.** `curl -X OPTIONS` on `api_status.php` returns **500** on both hosts. Every version of that file in this repo short-circuits OPTIONS to **204 before any DB code runs** -- `origin/main`'s version is written for 50webs' PHP 5.2.17 precisely to guarantee that. A 500-with-SQLSTATE on OPTIONS is impossible for the current code. The live body also leaks raw SQLSTATE (the repo `error_log()`s it and returns `"Database query failed"`), omits the `total_records` key the repo always emits on success, and formats `timestamp` with a `UTC` suffix the repo never produces.

**3. Neither deploy shipped it.** At `c755a015c1cc`, `grep -c "api_status"` returned **0** in both `deploy-movieshows-all.yml` and `deploy-movieshows3-hotfix.yml`. Corroboration: full-deploy run `46595427586` **succeeded at 2026-12-01T07:04:34Z, 21 minutes before** the 07:25:03Z failure, and the endpoint still 500'd.

So the trigger was not a password rotation. The stale build kept its **own** hardcoded password, and nothing ever replaced the build.

## Why the existing diagnosis did not get there

`7f0a5522ee41` (PR #1283) and `updates/2026-12-01-movies-refresh-500-diagnosis.md` already documented this failure. That change is good and is not reverted: it passes the redacted 5xx body through `http_error_detail()` so the `[1045]` becomes visible, and fails fast on credential errors instead of sleeping through retries.

Its **remediation advice is wrong** and would have cost the owner a password reset to fix nothing:

> "reset `ejaguiar1_tvmoviestrailers`'s MySQL password in the 50webs control panel"

That is refuted by `get-movies.php` authenticating as that exact user through that exact config, server-side, right now. Its supporting evidence -- two candidate passwords from disk failing when tested **from this workstation** (`@'142.181.21.3'`) -- are off-host rejections by *grant*, which say nothing about the server's `@'localhost'` credential. A password reset would change a working credential in pursuit of a stale file.

## What changed

`tools/run_movies_refresh.py` -- **untouched**. Site PHP -- **untouched**. The repo copy of `log/api_status.php` was already correct.

### `.github/workflows/deploy-movieshows-all.yml`

The file was absent (count 0). Added one entry to each of the three domain blocks, immediately after the `api/test-db.php` anchor so it ships beside the `db-config.php` it depends on:

```python
('TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php', 'findtorontoevents.ca/MOVIESHOWS3/log', 'api_status.php'),
('TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php', 'tdotevent.ca/MOVIESHOWS3/log',       'api_status.php'),
('TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php', 'MOVIESHOWS3/log',                    'api_status.php'),
```

Plus a post-deploy assertion in the first block:

```python
status = successful_object(
    request_json('https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php', 45),
    'api_status.php row-count oracle',
)
print('   api_status.php verified  total_records=' + str(count(status, 'total_records')))
```

### `.github/workflows/deploy-movieshows3-hotfix.yml`

`origin/main` **already** ships `log/api_status.php` in both of this workflow's file lists (lines 34 and 76) -- that part needed no change, and adding it again would have produced a duplicate `STOR`. What it lacked was any verification of the endpoint. Its `Verify both sites respond` step only checks that `/MOVIESHOWS3/` returns *some* status, which is exactly why this outage ran five days unnoticed while the site looked healthy.

Two steps added:

- **`Verify api_status.php row-count oracle on both hosts`** -- fails the deploy unless each host returns HTTP 200 **with** `"success":true` **and** `"total_records"`. This is the actual contract `run_movies_refresh.py` enforces.
- **`Verify api_status.php OPTIONS fingerprint`** -- fails unless OPTIONS returns `204`, which only a current build can do. A direct regression test for the drift that caused this outage, and the one check that still works if the server-side artifact is replaced outside these workflows.

The immediate repair therefore needs **no code change at all**: `gh workflow run "Deploy MOVIESHOWS3 Hotfix" --ref main`. That workflow has not run since 2026-11-26 -- before the credentials inside the stale build died.

## Why "make it optional" was rejected

The tempting fix -- treat a 500 from `api_status.php` as a warning -- was considered and rejected. That endpoint is the only thing proving the refresh **persisted** the rows it reports adding. Making it optional would let the job report success while writing nothing, converting a loud failure into silent data loss. It is a hard reconciliation gate by design; the repair belongs in deployment, not in the gate.

## Verification

```
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/deploy-movieshows-all.yml'))"
  -> YAML OK; steps: [checkout, 'Deploy to findtorontoevents.ca (50webs FTP)',
     'Deploy to tdotevent.ca (50webs FTP)', 'Deploy to torontoevent.net (GoDaddy FTP)',
     'Initialize and verify rating metadata on both databases', 'Verify all sites respond']

python3 -c "import yaml; yaml.safe_load(open('.github/workflows/deploy-movieshows3-hotfix.yml'))"
  -> YAML OK; steps: [checkout,
     'Deploy MOVIESHOWS3 files to findtorontoevents.ca (50webs)',
     'Deploy MOVIESHOWS3 files to torontoevent.net (GoDaddy)',
     'Verify both sites respond',
     'Verify api_status.php row-count oracle on both hosts',
     'Verify api_status.php OPTIONS fingerprint']

# each inline `python3 -c` block, dedented then ast.parse'd
  deploy-movieshows-all.yml     block 1/2/3: SYNTAX OK
  deploy-movieshows3-hotfix.yml block 1/2:   SYNTAX OK

grep -c 'MOVIESHOWS3/log/api_status.php'
  deploy-movieshows-all.yml     -> 4   (3 tuples + 1 assertion URL)
  deploy-movieshows3-hotfix.yml -> 4   (2 pre-existing tuples + 2 verify URLs)

git diff -U0 -- <file> | grep '^+' | grep -v '^+++' | LC_ALL=C grep -c '[^ -~]'
  deploy-movieshows-all.yml     -> 0
  deploy-movieshows3-hotfix.yml -> 0
  reports/GHA_FETCH_MOVIES_500_2026-12-02.md -> 0
```

### Not verified (blocked, stated rather than glossed)

The deploy has **since been run and verified**. An earlier draft of this file
reported "FTP from this workstation is dead" after `error_perm 530 Login
authentication failed` -- **that was a wrong password, not an FTP outage.** With
the correct credential both hosts authenticate fine (`ftps2.50webs.com` needs
`FTP_TLS` + `prot_p()`; `torontoevent.net` is plain `FTP`). Do not infer a network
fault from a single 530.

Backups taken before the upload (also the rollback path):

```
/tmp/movies_rollback/{fc,td,tn}_api_status.php.bak   # 2068 bytes each, pre-repair
```

Upload result, 2026-12-02T02:58Z:

```
findtorontoevents.ca   STOR ok -> server size=3205  MATCH
tdotevent.ca           STOR ok -> server size=3205  MATCH
torontoevent.net       STOR ok -> server size=3205  MATCH
```

Acceptance probes across all three hosts, 2026-12-02T02:59Z:

```
OPTIONS -> 204 on findtorontoevents.ca, tdotevent.ca, torontoevent.net  (was 500)
GET     -> 200, {"success":true,"total_records":8150,...} on all three
```

End-to-end proof that the workflow is repaired, not just the file -- the exact job
that had failed five consecutive days:

```
gh run view 46799179501 --json conclusion        -> "success"
VERIFIED https://findtorontoevents.ca: added=16 total_records=8166
VERIFIED https://torontoevent.net:     added=16 total_records=8166
```

`total_records` moved 8150 -> 8166 on both hosts, so `run_movies_refresh.py`'s
pre/post reconciliation gate is satisfied rather than bypassed. These commands
remain valid for re-verification:

```
curl -s -o /dev/null -w '%{http_code}\n' -X OPTIONS https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php   # expect 204
curl -s https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php    # expect success:true + total_records
curl -s https://torontoevent.net/MOVIESHOWS3/log/api_status.php
gh workflow run "Refresh Movies Databases (50webs + GoDaddy)" --ref main
```

## Lesson

A page returning 200 says nothing about the job that runs nightly. `Verify both sites respond` passed for five days while the workflow's mandatory pre-flight endpoint returned 500 -- because it verified a *directory*, not a *contract*. Worse, a file that is correct in the repository and absent from the deploy manifest looks fixed in review, survives deploys, and only reveals itself when the credential inside its stale server-side copy silently expires. When a scheduled job hard-depends on an endpoint, the deploy manifest needs a `grep` test and the deploy needs to assert the endpoint's contract.

A second, smaller lesson: a single `530 Login authentication failed` is a
credential error, not proof of an outage. It was written up here as "FTP is dead"
and that wrong conclusion delayed the repair by a day and pushed the fix into a
dispatched workflow instead of a direct upload. Verify a 530 against a known-good
credential before downgrading a transport to unreachable.
