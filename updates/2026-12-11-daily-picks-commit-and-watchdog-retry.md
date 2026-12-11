# 2026-12-11 — daily picks commit could never land; watchdog redded on one non-JSON body; four DB timeouts still broken

Rebased onto `origin/main` `edf58b4d57d` after parallel agents landed several
competing PRs. This doc records what was still broken on main at that point.

## 1. #2125 — `daily-top-picks-filter` green every 4 h, data commit never landed

**Broken.** `audit_dashboard/data/daily_top_picks_filter.json` on main reads
`generated_at: 2026-12-05T08:26:18.615749+00:00`, `robust_panel: ["kimi_direct"]`,
`n_picks: 0`.

The commit step did `git add`, `git commit`, then up to five rounds of

```
git fetch --depth=1 origin main && git rebase origin/main && git push origin main
```

with `git rebase --abort` between rounds. The checkout *is* the base the commit was
made on, so any run where another generator had already rewritten the same JSON
produced an add/add conflict on replay — deterministically, every round. The loop then
printed a `::warning::` and `exit 0`, so the job stayed green while the file never
moved.

**Changed.** The step now calls `.github/scripts/safe_commit_push.sh` with
`SAFE_COMMIT_INDEX_ONLY=1` (the pattern `crypto-intraday-sim.yml` uses for generated
data). That mode fetches the current origin tip and builds a commit whose parent is
that tip and whose tree is origin's tree with only this path replaced, so there is no
rebase and no add/add. It exits 0 by itself when origin already holds identical bytes,
replacing the old "no changes" guard.

**Not yet verified at runtime.** The fix can only be proven by a 4-hourly run whose
commit moves `generated_at` past 2026-12-05. That is the post-merge check.

## 2. #2110 (watchdog half) — one non-JSON 200 was a verdict

**Broken.** `Deploy Health Watchdog` was the only failing workflow in the last 300
runs (run `48774165536`, 11:33Z; green again 19 minutes later). `classify()` treats a
200 with a non-JSON body as `fail`, and `probe()` returned that first sample with no
retry — transport errors were retried, but a non-JSON body never raises one. The shared
host answers torontoevent.net with an HTML/empty body intermittently from hosted
runners while probes from outside returned JSON 12/12.

The same red also printed the credential hint `drift + 1045 in the same check` when
neither `1045` nor `503` appeared anywhere in the log, because the hint fired on any
`drift and failures` pair. At the 100-secret cap, following that advice would overwrite
a working credential.

**Changed.** `tools/deploy_health_watchdog.py`:

- `probe()` retries a 200 whose body does not parse as JSON, within the same `attempts`
  budget used for transport errors. `classify()` is untouched, so "200 but body is not
  JSON" still fails — but only when *every* attempt is non-JSON. HTTP error statuses
  are still returned immediately (deterministic).
- the hint moved into `failure_hint(drift, failures)` and returns `""` unless a failure
  reason actually contains `1045` or `503`.

**Tests.** `tests/test_deploy_health_watchdog.py` gained four cases: non-JSON then JSON
passes on attempt 2; non-JSON on all attempts still fails; the hint is silent for a
transient non-JSON failure even with drift present; the hint requires drift plus a real
1045/503.

## 3. #2123 — four sites still passed a timeout the creds dict already holds

`tools/db_env.get_stocks_creds()` returns `connect_timeout` and `read_timeout`
(`tools/db_env.py:138-139`, `:176-177`, `:212-213`), so

```python
pymysql.connect(**get_stocks_creds(), connect_timeout=20)
```

raises `TypeError: Connection() got multiple values for keyword argument
'connect_timeout'` before any socket opens.

A parallel PR fixed `tools/backfill_null_pnl.py` on main, but an AST scan of every
git-tracked `*.py` still found **4** live sites at `edf58b4d57d`:

| Site | Extra kwargs | On a CI path? |
|---|---|---|
| `tools/daily_top_picks_filter.py:120` | `connect_timeout` | **yes** (4-hourly) |
| `audit_bug_investigation.py:25` | `connect_timeout`, `read_timeout` | no |
| `tools/ai_tournament/concentration_monitor.py:13` | `connect_timeout` | no |
| `tools/per_class_bootstrap_edge.py:23` | `connect_timeout` | no |

Each now copies the dict and pops the key before overriding.
`tools/daily_top_picks_filter.py` additionally prints the exception and its own reason
to stderr before falling back to the legacy `DB_PASS_STOCKS` path, because that silent
fallback is what hid the defect: the job was green on every run while the canonical
`DB_PASSWORDS_JSON` path never executed.

**New guard.** `tests/test_db_creds_no_duplicate_timeouts.py` parses every git-tracked
`*.py` with `ast` and fails when a `connect` call both `**`-expands a `*creds()` helper
and passes `connect_timeout`/`read_timeout`/`write_timeout`. The rule is intentionally
narrow (the expansion must be the call itself), which is why it reports exactly the
real defects and none of the six look-alikes verified as safe — those pass a filtered
*Name*, not a `Creds()` call.

## Verification

- `python3 -m pytest tests/test_deploy_health_watchdog.py tests/test_db_creds_no_duplicate_timeouts.py -q` → 18 passed
- AST re-scan for the #2123 class across all tracked `*.py` → 0 hits (was 4 on this base, 5 before the first pass)
- `actionlint .github/workflows/daily-top-picks-filter.yml` → OK
- `py_compile` on all edited/added files → OK

## Superseded work

PR #2134 fixed the same four `connect()` sites plus `auto-shutdown-monitor.yml`. Its
`auto-shutdown-monitor.yml` change was already covered by #2133 (merged), so #2134 is
superseded by this change and was closed with a pointer here.
