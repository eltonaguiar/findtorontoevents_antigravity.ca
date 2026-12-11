# 2026-12-11 — closed three CI defect classes: duplicate DB timeouts, a frozen data commit, and a flaky watchdog verdict

Triage of all 9 open issues and the single failing workflow at `origin/main`
`038b7cf5938`. Three were fixable in code and are fixed here; the rest are
documented as owner decisions at the end.

## 1. Issue #2123 — five `connect()` calls re-passed a timeout the creds dict already holds

**Broken.** `tools/db_env.get_stocks_creds()` returns `connect_timeout` and
`read_timeout` as part of the dict (`tools/db_env.py:138-139`, `:176-177`,
`:212-213`). Every call of the form

```python
pymysql.connect(**get_stocks_creds(), connect_timeout=20)
```

therefore raises

```
TypeError: Connection() got multiple values for keyword argument 'connect_timeout'
```

before any socket opens.

The issue reported this fixed for `tools/backfill_null_pnl.py:29` by PR #2122, but
that file at `038b7cf5938` still contains the defect — PR #2122 added
`tools/backfill_null_pnl_safe.py` instead of repairing the original.

Five sites, all real (AST scan, not grep):

| Site | Extra kwargs | On a CI path? |
|---|---|---|
| `tools/backfill_null_pnl.py:29` | `connect_timeout` | yes (`auto-shutdown-monitor`) |
| `tools/daily_top_picks_filter.py:120` | `connect_timeout` | **yes** (`daily-top-picks-filter`, 4-hourly) |
| `audit_bug_investigation.py:25` | `connect_timeout`, `read_timeout` | no |
| `tools/ai_tournament/concentration_monitor.py:13` | `connect_timeout` | no |
| `tools/per_class_bootstrap_edge.py:23` | `connect_timeout` | no |

**Changed.** Each site now copies the dict and pops the colliding key before
passing its own override:

```python
creds = get_stocks_creds()
creds.pop("connect_timeout", None)
return pymysql.connect(**creds, connect_timeout=20)
```

`tools/daily_top_picks_filter.py` additionally prints the exception and its own
reason to stderr before falling back to the legacy `DB_PASS_STOCKS` path, because a
silent fallback is what hid this defect: the job was green on every run while the
canonical `DB_PASSWORDS_JSON` path never executed.

**New guard.** `tests/test_db_creds_no_duplicate_timeouts.py` parses every
git-tracked `*.py` with `ast` and fails when a `connect` call both `**`-expands a
`*creds()` helper and passes `connect_timeout`/`read_timeout`/`write_timeout`. The
rule is intentionally narrow (the expansion must be the call itself), which is why
it reports exactly the five defects above and none of the six look-alikes the issue
verified as safe — those pass a filtered *Name*, not a `Creds()` call.

## 2. Issue #2125 — `daily-top-picks-filter` was green every 4 h but never landed its commit

**Broken.** The published `audit_dashboard/data/daily_top_picks_filter.json` on
`main` still reads `generated_at: 2026-12-05T08:26:18.615749+00:00` with
`robust_panel: ["kimi_direct"]` and `n_picks: 0`.

The commit step did `git add`, `git commit`, then up to five rounds of

```
git fetch --depth=1 origin main && git rebase origin/main && git push origin main
```

with `git rebase --abort` between rounds. Because the checkout *is* the base the
commit was made on, any run where another generator had already rewritten the same
JSON produced an add/add conflict on replay — every round, deterministically. The
loop then printed a `::warning::` and `exit 0`, so the job stayed green while the
file never moved.

**Changed.** `.github/workflows/daily-top-picks-filter.yml` now calls
`.github/scripts/safe_commit_push.sh` with `SAFE_COMMIT_INDEX_ONLY=1` (the pattern
`crypto-intraday-sim.yml` uses for generated data). That mode fetches the current
origin tip and builds a commit whose parent is that tip and whose tree is origin's
tree with only this path replaced, so there is no rebase and no add/add conflict. It
exits 0 by itself when origin already holds identical bytes, replacing the old
"no changes" guard.

## 3. Issue #2110 (watchdog half) — one non-JSON body was enough to red the run

**Broken.** `Deploy Health Watchdog` was the only failing workflow in the last 300
runs (run `48774165536`, 11:33Z; green again 19 minutes later). `classify()` treats
a 200 with a non-JSON body as `fail`, and `probe()` returned that first sample with
no retry — transport errors were retried, but a non-JSON body never raises one. The
shared host answers torontoevent.net with an HTML/empty body intermittently from
hosted runners while probes from outside returned JSON 12/12.

The same red also printed the credential hint `drift + 1045 in the same check` when
neither `1045` nor `503` appeared anywhere in the log, because the hint fired on any
`drift and failures` pair. At the 100-secret cap, following that advice would
overwrite a working credential.

**Changed.** `tools/deploy_health_watchdog.py`:

- `probe()` retries a 200 whose body does not parse as JSON, up to the same
  `attempts` budget as transport errors. `classify()` is untouched, so
  "200 but body is not JSON" still fails — but only when *every* attempt is
  non-JSON. HTTP error statuses are still returned immediately (deterministic).
- the hint moved into `failure_hint(drift, failures)` and returns `""` unless a
  failure reason actually contains `1045` or `503`.

**Tests.** `tests/test_deploy_health_watchdog.py` gained four cases: a non-JSON body
followed by JSON passes on attempt 2; non-JSON on all three attempts still fails;
the hint is silent for a transient non-JSON failure with drift present; the hint
needs both drift and a 1045/503 failure.

## Verification

```
python3 -m pytest tests/test_deploy_health_watchdog.py tests/test_db_creds_no_duplicate_timeouts.py -q
python3 -c "import yaml,sys; d=yaml.safe_load(open('.github/workflows/daily-top-picks-filter.yml')); assert d['jobs']['regenerate']"
# AST re-scan for the #2123 class across all tracked *.py -> 0 hits
```

The AST scan that found 5 defects before the change reports 0 after it.

## Not changed — owner decisions

- **#2116** (83 secret names referenced but absent, store at the 100 cap). Adding or
  renaming a secret requires freeing a slot and deletion is irreversible. Comment
  already records the only available remediation (fallbacks/aliases/variables).
- **#2110 (FTP half).** `torontoevent-deploy-riseoftheclaw.yml` already retries 4×45 s;
  its red is the retry budget being consumed by an egress outage. Needs a self-hosted
  runner or an accepted red, not a code change.
- **#1984** (pip cache in ~156 workflows). The measured `Install dependencies` step is
  0.7 min on `alpha-engine-live`; caching is not where the time goes.
- **#1931** (alpha-engine-live ~45 min/run). The dominant step is the 33-min full
  cycle, not the 12.2-min MySQL sync.
- **#2118** (analyst-tracker empty leaderboards). The `git add` glob half is already
  fixed by #2126; the remaining cause is 0 predictions extracted (scrapling without
  `[fetchers]`, Reddit 403). Needs a live scrape run to verify, not a blind edit.
