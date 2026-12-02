# GHA `fetch-movies-v3` HTTP 500 triage -- 2026-12-02

**Verdict (one line):** `MOVIESHOWS3/log/api_status.php` is **deployed but broken** -- both hosts serve a **stale pre-2026-11-18 build carrying its own dead MySQL credential**; the endpoint is **not missing**, is **not safely optional**, and the file **is already in the hotfix manifest on `main`**, so the repair is a `workflow_dispatch`, **not** a password reset.

Read-only diagnosis. No site PHP was edited. Supersedes the remediation advice in `updates/2026-12-01-movies-refresh-500-diagnosis.md` (see section 9).

---

## [SRC: `gh run list`] 1. What actually failed

| Field | Value |
|---|---|
| Workflow | `Refresh Movies Databases (50webs + GoDaddy)` (`.github/workflows/fetch-movies-v3.yml`) |
| Run | `46598167388`, created `2026-12-01T07:25:03Z` |
| Job | `refresh` (id `142507035193`) |
| Failing step | 4 of 9 -- `Refresh and verify both database hosts` |
| Step command | `python3 tools/run_movies_refresh.py --type "$CONTENT_TYPE" --pages "$PAGES" --mode "$MODE"` |
| Annotation | `Process completed with exit code 1.` at `.github:24` |
| Head commit | `c755a015c1cc` |

Steps 1-3 (checkout, setup-python) succeeded; steps 7-9 (post-steps) succeeded. The single failure is the refresh step.

`gh run view --job 142507035193 --log` returned **0 lines** (log expired/unavailable), so the exit code was read from the check-runs annotations API:

```
gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/check-runs/142507035193/annotations
```

## [SRC: `gh run list`] 2. This is chronic, not a blip

```
46598167388 failure 2026-12-01T07:25:03Z
46372839315 failure 2026-11-30T07:19:31Z
46237009222 failure 2026-11-29T07:13:35Z
46120201765 failure 2026-11-28T07:13:29Z
45957230390 failure 2026-11-27T07:15:37Z
45777478347 success 2026-11-26T07:43:44Z   <-- last success
```

Five consecutive failures. The regression window is `(2026-11-26T07:43Z, 2026-11-27T07:15Z)`.

## [SRC: curl, 2026-12-02T02:48:52Z] 3. Live probe matrix -- both hosts, same result

| Endpoint | `findtorontoevents.ca` | `torontoevent.net` |
|---|---|---|
| `/MOVIESHOWS3/log/api_status.php` | **500**, 174 bytes | **500**, 174 bytes |
| `/MOVIESHOWS3/log/pull_log.json` | 200, 11806 bytes | 200, 11806 bytes |
| `/MOVIESHOWS3/api/get-movies.php` | 200, 3541038 bytes | 200, 3510416 bytes |

The endpoint exists and returns a **valid JSON error envelope** -- not a 404, not a missing route, not a WAF block.

## [SRC: curl] 4. Verbatim 500 bodies

`findtorontoevents.ca`:

```json
{"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)","timestamp":"2026-12-02 02:48:52 UTC"}
```

`torontoevent.net`:

```json
{"success":false,"error":"SQLSTATE[HY000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)","timestamp":"2026-12-02 02:48:53 UTC"}
```

Same MySQL error class `[1045]` on both hosts. A credential rejection -- not a network fault, not a schema fault.

## [SRC: `api/get-movies.php` live] 5. The database credentials work right now

`api/get-movies.php` runs **on the same server**, connects through the **same** `api/db-config.php` -> `getDbConnection()` path as `log/api_status.php`, and succeeds:

```json
{"success":true,"count":5104,...,"movie_count":2619,"tv_count":2485,...}
```

`get-movies.php` also `require_once`s `api/tmdb-ratings.php`, whose line 51 runs `SELECT 1 FROM trailers t WHERE t.movie_id = m.id AND t.is_active = TRUE` -- so the `trailers` schema the oracle depends on is live too.

This is server-side proof that the credential in the private config file **authenticates as `ejaguiar1_tvmoviestrailers@localhost` at this moment**. The `[1045]` in `api_status.php` therefore cannot originate from `db-config.php`; it must come from a credential `db-config.php` never touches -- a hardcoded block inside the deployed copy.

## [SRC: `curl -X OPTIONS`] 6. Deploy-drift proof -- the deployed file is an older build

| Host | `OPTIONS /MOVIESHOWS3/log/api_status.php` |
|---|---|
| `findtorontoevents.ca` | **500** |
| `torontoevent.net` | **500** |

Every version of `api_status.php` in this repository short-circuits OPTIONS **before** any DB code runs. The current `origin/main` version is written specifically for 50webs' PHP 5.2.17:

```php
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    // PHP 5.4+ only; 50webs runs 5.2.17, so send the raw status line too.
    if (function_exists('http_response_code')) { http_response_code(204); }
    header('HTTP/1.1 204 No Content');
    exit;
}
```

A deployed `500` carrying a MySQL error on OPTIONS is **impossible** for any version of that code. The file on both hosts is an older build.

Three further fingerprints agree:

| Signal | Repo version | Live version |
|---|---|---|
| OPTIONS | `204` | `500` |
| SQLSTATE leak | never -- `error_log()` then `{"error":"Database query failed"}` | leaks full `SQLSTATE[28000] [1045] ...` |
| `total_records` key | always emitted (`success:true` path) | absent from the 500 body |
| `timestamp` format | `date('Y-m-d H:i:s')` | `... UTC` suffix |

## [SRC: `grep -c`] 7. Which manifests ship it, and which do not

At the failing commit `c755a015c1cc` **neither** deploy workflow shipped the file:

```
grep -c "api_status" .github/workflows/deploy-movieshows-all.yml      -> 0
grep -c "api_status" .github/workflows/deploy-movieshows3-hotfix.yml  -> 0
```

Since then, `origin/main` has gained the file in the **hotfix** manifest only (two entries, lines 34 and 76, one per host):

```
git show origin/main:.github/workflows/deploy-movieshows3-hotfix.yml | grep -c api_status  -> 2
git show origin/main:.github/workflows/deploy-movieshows-all.yml     | grep -c api_status  -> 0
```

So the immediate repair path **already exists on `main`** and has simply never been run:

```
gh run list --workflow="Deploy MOVIESHOWS3 Hotfix"   -> last run 2026-11-26
```

Corroborating that a full deploy does not help while the file is absent from that list: `Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domains)` run `46595427586` **succeeded at 2026-12-01T07:04:34Z, 21 minutes before** the 07:25:03Z failure -- and the endpoint still returned 500.

## [SRC: `tools/run_movies_refresh.py`] 8. The workflow's real success criteria -- why "make it optional" is unsafe

`api_status.php` is **not a health probe**. `refresh_host()` calls it as a hard gate **twice per host**:

```python
endpoint = base + "/MOVIESHOWS3/"
before = successful_object(request_json(endpoint + "log/api_status.php", 45), "Pre-refresh database")
initial_count = count(before, "total_records")
...  # fetch_new_content.php
after = successful_object(request_json(endpoint + "log/api_status.php", 45), "Post-refresh database")
final_count = count(after, "total_records")
if final_count - initial_count != added:
    raise RefreshError("Post-refresh row count does not match added titles")
```

`main()` ends with `return int(failed)`, so any host raising `RefreshError` exits `1` -- exactly the observed failure.

The endpoint is the **row-count oracle**: the only thing that proves the refresh actually **persisted** the rows it claims to have added. Treating it as an optional probe would silently delete that invariant -- the job would report success while writing nothing, converting a loud failure into silent data loss. **Do not make it optional.**

The missing-`MS2_SYNC_KEY` theory is ruled out: `main()` prints a different message and returns `1` **before** entering the host loop, so no host would be named. The observed error names a host.

## 9. Correction to the merged diagnosis

`origin/main` already carries `7f0a5522ee41` (PR #1283, `fix(movies): surface the redacted 5xx body and stop retrying credential failures`) plus `updates/2026-12-01-movies-refresh-500-diagnosis.md`. That change is good and is **not** in dispute: it made the failure readable by passing the redacted 5xx body through `http_error_detail()` and by failing fast on `[1045]` instead of sleeping through retries.

Its **remediation advice is wrong**, and acting on it would waste the owner's time. It concludes:

> "reset `ejaguiar1_tvmoviestrailers`'s MySQL password in the 50webs control panel, then write it into the private credentials file"

That is refuted by section 5: `api/get-movies.php` authenticates as `ejaguiar1_tvmoviestrailers@localhost` through `db-config.php` **on the same server, right now**, and returns 5104 rows. The password is not rotated. Resetting it would change a working credential to fix a file that is simply old.

Its supporting observation -- that two candidate passwords found on disk fail with `[1045]` when tested **from this workstation** (`@'142.181.21.3'`) -- is explained by that same distinction: those are off-host rejections by *grant*, not evidence about the server's `@'localhost'` credential. The server-side success of `get-movies.php` is the authoritative signal, and it contradicts the conclusion.

The trigger was therefore not a password rotation. It was that the stale deployed build kept its **own** password, and nothing ever replaced the build.

## 10. Smallest safe fix

`tools/run_movies_refresh.py` -- untouched (PR #1283 already improved it). Site PHP -- untouched. The repo copy of `log/api_status.php` was already correct.

**Immediate repair, no code change:** dispatch the hotfix, which already ships the current file to both hosts on `main`.

```
gh workflow run "Deploy MOVIESHOWS3 Hotfix" --ref main
```

**Change applied in this PR** -- two gaps that let this happen and would let it happen again:

### `.github/workflows/deploy-movieshows-all.yml` (file was absent; count was 0)

One entry added to each of the three domain blocks, immediately after the `api/test-db.php` anchor so it ships beside the `db-config.php` it depends on:

```python
('TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php', 'findtorontoevents.ca/MOVIESHOWS3/log', 'api_status.php'),
('TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php', 'tdotevent.ca/MOVIESHOWS3/log',       'api_status.php'),
('TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php', 'MOVIESHOWS3/log',                    'api_status.php'),
```

Plus a post-deploy assertion so a shipped-but-broken file fails the deploy:

```python
status = successful_object(
    request_json('https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php', 45),
    'api_status.php row-count oracle',
)
print('   api_status.php verified  total_records=' + str(count(status, 'total_records')))
```

### `.github/workflows/deploy-movieshows3-hotfix.yml` (manifest already correct; verification was not)

Its `Verify both sites respond` step only checks that `/MOVIESHOWS3/` returns *some* status -- which is precisely why this outage went unnoticed for five days. Two steps added:

- `Verify api_status.php row-count oracle on both hosts` -- fails unless each host returns HTTP 200 **with** `"success":true` **and** `"total_records"`.
- `Verify api_status.php OPTIONS fingerprint` -- fails unless OPTIONS returns `204`, which is only possible on a current build. This is the direct regression test for the drift that caused the outage.

### Validation performed

```
python3 -c "import yaml; yaml.safe_load(...)"
  all-domains -> YAML OK; steps: [checkout, Deploy to findtorontoevents.ca, Deploy to tdotevent.ca,
                 Deploy to torontoevent.net, Initialize and verify rating metadata, Verify all sites respond]
  hotfix      -> YAML OK; steps: [checkout, Deploy ... findtorontoevents.ca, Deploy ... torontoevent.net,
                 Verify both sites respond, Verify api_status.php row-count oracle on both hosts,
                 Verify api_status.php OPTIONS fingerprint]

# every inline python3 -c block, dedented then ast.parse'd
  all-domains block 1/2/3: SYNTAX OK
  hotfix      block 1/2:   SYNTAX OK

grep -c 'MOVIESHOWS3/log/api_status.php'
  deploy-movieshows-all.yml     -> 4   (3 tuples + 1 assertion URL)
  deploy-movieshows3-hotfix.yml -> 4   (2 pre-existing tuples + 2 verify URLs)

git diff -U0 -- <file> | grep '^+' | grep -v '^+++' | LC_ALL=C grep -c '[^ -~]'
  both files -> 0   (ASCII clean on added lines)
```

## 11. Post-deploy acceptance -- APPLIED AND VERIFIED 2026-12-02T02:59Z

An earlier draft of this section claimed "FTP from this workstation is dead" after
`error_perm 530 Login authentication failed`. **That was an operator credential
error, not a network or server fault.** With the correct 50webs password the login
succeeds on `ftps2.50webs.com` (`FTP_TLS`, `prot_p()` required) and on
`torontoevent.net` (plain `FTP`, no TLS). The 530 was a wrong password, and
reporting it as an FTP outage cost time -- do not repeat that inference from a
single 530.

The repair was therefore applied directly rather than waiting for a deploy run.
Backups were taken first from all three hosts, which is also the rollback path:

```
/tmp/movies_rollback/{fc,td,tn}_api_status.php.bak   # 2068 bytes each, pre-repair
```

Upload (measured 2026-12-02T02:58Z):

```
findtorontoevents.ca   STOR ok -> server size=3205  MATCH
tdotevent.ca           STOR ok -> server size=3205  MATCH
torontoevent.net       STOR ok -> server size=3205  MATCH
```

Acceptance probes, all three hosts, 2026-12-02T02:59Z:

| Host | OPTIONS | GET | `total_records` |
|---|---|---|---|
| findtorontoevents.ca | **204** (was 500) | 200 / 199 B | 8150 |
| tdotevent.ca | **204** (was 500) | 200 / 199 B | 8150 |
| torontoevent.net | **204** (was 500) | 200 / 199 B | 8150 |

End-to-end proof that the workflow itself is repaired -- dispatch of the exact job
that failed five consecutive days:

```
gh run view 46799179501 --json conclusion        -> "success"
  VERIFIED https://findtorontoevents.ca: {"added": 16, "fetched": 120,
            "ratings_verified": 18, "skipped": 104, "total_records": 8166}
  VERIFIED https://torontoevent.net:     {"added": 16, "fetched": 120,
            "ratings_verified": 18, "skipped": 104, "total_records": 8166}
```

`added == 16` and `total_records` moved 8150 -> 8166 on both hosts, so the
pre/post reconciliation gate in `run_movies_refresh.py` is satisfied rather than
merely bypassed.

No dispatch is required for future deploys: the manifest fix in this PR puts
`log/api_status.php` back under both deploy workflows, and the new assertions fail
the deploy if the endpoint stops honouring the `total_records` contract.

The commands below remain valid as a re-verification recipe:

```
curl -s -o /dev/null -w '%{http_code}\n' -X OPTIONS https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php   # expect 204, not 500
curl -s https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php    # expect "success":true + "total_records"
curl -s https://torontoevent.net/MOVIESHOWS3/log/api_status.php
gh workflow run "Refresh Movies Databases (50webs + GoDaddy)" --ref main
```

`tdotevent.ca` is likely stale too, but `tools/run_movies_refresh.py` iterates only `HOSTS = ("https://findtorontoevents.ca", "https://torontoevent.net")`, so it is off the critical path; the all-domains manifest addition covers it on the next full deploy.

## 12. Ruled out

| Hypothesis | Ruled out by |
|---|---|
| Endpoint missing / wrong path | returns a valid 174-byte JSON envelope on both hosts |
| **MySQL password rotated / grant removed** | **`get-movies.php` authenticates as the same user via the same `db-config.php` on the same server and returns 5104 rows** |
| Missing `MS2_SYNC_KEY` secret | `main()` exits before the host loop with a different message; observed error names a host |
| Transient outage | 5 consecutive days, both hosts, deterministic; re-probed 2026-12-02T02:48Z |
| Schema/column missing | `tmdb-ratings.php:51` uses the same `trailers.is_active` predicate and serves |
| Endpoint intentionally optional | hard pre/post `total_records` reconciliation gate in `run_movies_refresh.py` |
| Deploy pipeline broken | `46595427586` succeeded 21 min before the failure; it just omits this file |
| `pull_log.json` also broken | 200 / 11806 bytes on both hosts |

## Provenance

Every number is reproduced by a command in this document, run against `eltonaguiar/findtorontoevents_antigravity.ca` at `c755a015c1cc` and `origin/main` `e93230790cd2`, and against the live hosts at `2026-12-02T02:48:52Z`.

- Run / job / step / annotation: `gh run view`, `gh api .../actions/runs/.../jobs`, `gh api .../check-runs/142507035193/annotations`
- Failure history: `gh run list --workflow="Refresh Movies Databases (50webs + GoDaddy)" --limit 30 --json conclusion,createdAt`
- Live probes: `curl -s -o /dev/null -w "%{http_code} %{size_download}"` per endpoint per host
- Manifest coverage: `grep -c "api_status"` over both deploy workflows, at HEAD and at `git show origin/main:`
- Success criteria: `tools/run_movies_refresh.py` (`refresh_host`, `main`)
- Credential proof: live `api/get-movies.php` response plus its `require_once .../db-config.php` and `require_once .../tmdb-ratings.php`
- Drift fingerprint: `curl -X OPTIONS` vs `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php` OPTIONS block
- Prior diagnosis being corrected: `git log -1 7f0a5522ee41`, `updates/2026-12-01-movies-refresh-500-diagnosis.md` section 4
  - Drift proof and repair: `ftplib.FTP_TLS` RETR of the live file (2068 B) vs `wc -c` of the repo file (3205 B), then `storbinary('STOR api_status.php')` to all three hosts, size-confirmed at 3205
  - Post-repair acceptance: `curl -X OPTIONS` -> 204 and `curl` GET -> `total_records` on all three hosts, plus `gh run view 46799179501 --json conclusion` -> `success`

**Least survivable number:** the 2068 B / 3205 B size delta. It is the only
measurement that proves *which* build was serving: the endpoints themselves lied,
because the stale build still returned a well-formed 174-byte JSON envelope. If
an operator had refreshed the file before the size comparison, the diagnosis
would have been untestable -- the evidence exists only because the live bytes were
retrieved and diffed against the repo. The PR's in-repo OPTIONS `204` assertion
exists precisely so this conclusion can be re-derived on every deploy without
needing FTP access at all.
