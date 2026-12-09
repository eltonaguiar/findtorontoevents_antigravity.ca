# Scheduled-job quality: ci-tests matrix, kimi crons, targeted pip caching

Four items from the scheduled-fleet review. One turned out to be already fixed; the
other three are changes here.

## 1. audit-dashboard step 39 — root cause found, already fixed on main

Run `48220442829` (schedule, 2026-12-09T03:22Z) failed
**"Generate dashboard payload and build HTML"**. The job log (via
`/actions/jobs/<id>/logs`, not the empty run-level archive) gives it exactly:

```
File "audit_trail/dashboard_generator.py", line 9563, in collect_all_picks
    if gm_stocks and gm_stocks.get("consensus_picks"):
AttributeError: 'list' object has no attribute 'get'
```

`data/goldmine/stock_picks.json` had been rewritten as a **bare list** of 19 picks
where this block expects a dict carrying `consensus_picks`. One optional source
aborted the entire payload build, so `/audit` stayed frozen on the 00:36 payload
(`generated_at 2026-12-09T01:25:03Z`) while every other source was healthy — which is
also why step 56 (freshness) then failed with *"published payload ... is 3.4h old >
3.0h threshold"*, i.e. a cascade, not a second bug.

**Already fixed** by `e8419d1b92` *"fix(audit): one optional source must not abort the
whole /audit payload"* (landed 05:27Z, after the 03:22Z failure). It adds the
`isinstance(gm_stocks, list)` guard at line 9573 that skips the source with a warning
instead of dereferencing it. No change needed here.

Frequency check across the last 20 audit-dashboard runs: 9 failed. The recurring one
is **"Resolve active picks (TP/SL/time exits) across all systems"** (3 runs), then
"Commit updated data" (2, the promisor gap fixed in #1797) and freshness (2). Step 39
appeared **once**. So step 39 was a one-off schema break, not the chronic failure.

## 2. ci-tests: one matrix leg on PRs

The export window is 849 runs / 14,106 minutes / 60.73% failure = **8,566 wasted
minutes**, the repo's largest cost item. It is not a main-branch regression: the last
12 `main` runs are 5 success + 7 cancelled (latest-wins concurrency) and **0
failures**. The RED verdict came from run `48284241552` on branch
`fix/forward-trackers-20261209`. The cost is PR churn.

On a PR, the 3.11 and 3.12 legs run the same assertions against the same code, so the
3.11 leg is pure duplication there. Matrix is now:

```yaml
python-version: ${{ github.event_name == 'pull_request' && fromJSON('["3.12"]') || fromJSON('["3.11", "3.12"]') }}
```

Both legs still run on `main`, `push`, `schedule` and `workflow_dispatch`, so a real
interpreter incompatibility still lands where it matters.

**Safe against merge blocking:** the active `protect main` ruleset has **no
required_status_checks** (checked via `/repos/.../rulesets`: `"rules": []` for that
type), and classic branch protection is disabled. A PR that never reports
`test (3.11)` therefore cannot be blocked by its absence.

## 3. pip caching — done, but only where it pays

The instruction was to double-check quota and configuration first, and that check
changed the answer:

| check | measured |
|---|---|
| Cache quota in use | **6.93 GB of 10 GB** (36 caches) — only ~3 GB free |
| Largest caches | ci-tests pip 1,245 MB + 551 MB, setup-python 606 MB ×4, site-mirror 511 MB |
| `pip install` duration in the hot uncached workflows | copy-trader-intelligence `pip install requests pymysql` = **0.1 min**; baby-strat-forward-paper `pip install --upgrade pip` = **0.8 min** |

So a blanket "add caching to the 252 workflows without it" would have been wrong twice
over: it would overflow the quota *and* most of those installs take seconds. The real
time in those workflows is Python, not pip (copy-trader-intelligence: a 27.5-min step
around a 0.1-min install; baby-strat-forward-paper: 21.2 min in
`update_forward_matches.py`).

The correct target is a workflow that installs a **requirements file** (where caching
pays) and has no cache. 21 workflows match; `ci-tests` was excluded because it already
caches via `actions/cache` (the 1,245 MB entry). The six highest-cost remaining
targets get `cache: 'pip'` keyed on the exact file they install:

| workflow | cost (min) | installs |
|---|---|---|
| verification-tests | 647 | `pip install -r requirements.txt` |
| ueps-pick-runner | 636 | `pip install -r requirements.txt` |
| market_beating | 313 | `pip install -r requirements.txt` |
| self_optimizing_trading | 176 | `pip install -r requirements.txt` |
| autonomous_trading | 165 | `pip install -r requirements.txt` |
| live_trading | 140 | `pip install -r requirements.txt` |

Each adds `cache: 'pip'` + `cache-dependency-path: requirements.txt` to an existing
`actions/setup-python@v7` step. Six caches at a typical ~150 MB keeps usage near 7.8 GB,
inside the 10 GB limit.

## 4. kimi-feb172026-live: three crons fired at the same instant

All three crons sat on minute `:32`, and `32 */4` / `32 0` are strict subsets of
`32 */2`, so GitHub started **multiple runs of this `contents: write` workflow at
once**: three at 00:32 (scan + validate + optimize) and two at every 4-hour boundary
(scan + validate).

Each mode now keeps its own minute:

```yaml
- cron: '32 */2 * * *'   # scan
- cron: '47 */4 * * *'   # validate
- cron: '12 0 * * *'     # optimize
```

Verified with the repo's cron evaluator over a 120-day window:

| | before | after |
|---|---|---|
| total runs | 2,280 | **2,280** |
| slots with 2+ runs at once | **720** | **0** |
| intra-workflow cron overlap | 720 (`*/2`×`*/4`), 120 (`*/2`×`0`) | **0** |
| mode coverage per hour | — | **identical, every hour** |

The hour field still reads `'0'` / `'*/4'` / `'*/2'`, so the existing routing code is
untouched (`MIN_GUARDS` for kimi stays 2 and its comment is unchanged).

### An alternative that was tried and rejected

Collapsing to two disjoint crons (`32 */4` + `32 2-22/4`) and deriving the mode from
the clock hour produced **one** run per slot instead of preserving the multi-mode
slots — but the simulation showed it would cut scans from 12/day to 6/day, because the
old `*/2` cron contributed a scan at *every* even hour including the 4-hour validate
boundaries. That is a behaviour regression, so it was reverted in favour of de-syncing.
Same run count as before, no overlap, no change in what runs when.

## Verification

| check | result |
|---|---|
| `pytest` cron_collision + schedule_guard_invariant + workflow_lint_gate + concurrency_queue_policy + push_with_cadence_backoff | **84 passed**, 401 skipped |
| kimi cron evaluator, 120-day window | 0 overlaps; 720 simultaneous slots → 0; mode coverage unchanged |
| `actionlint` on all 8 changed workflows | diagnostics **identical to `origin/main`** (pre-existing SC2086/SC2002/SC2129 only, no new findings) |
| merge-blocking risk | ruleset `protect main` has no required status checks |
