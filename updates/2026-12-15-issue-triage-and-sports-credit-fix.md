# 2026-12-15 — Repo issue triage incorporated into plan v4 + sports CLV credit meter fix (#2303)

## 1. Fix: sports CLV credit meter records spend when 0 rows are written (#2303)

**Broken:** `live-monitor/pinnacle_closing_capture.py` `main()` nested
`writer.record_credit_use(...)` inside `if args.write and rows and not args.report_only:`.
A run that polled `/odds` (1 credit per sport) but wrote 0 CLV rows
(`pinnacle_missing`, `no_two_way_main_line`) never recorded its spend in
`lm_sports_credit_usage`, so the 450-credit monthly guard could stay at 0.

**Changed:** the guard is now `if args.write and not args.report_only:`.
`write_clv_rows` runs only when `rows` is non-empty; `record_credit_use` runs for
every sport in `_credits_by_sport(report)` regardless of whether rows exist.

**Verified:** `python -m pytest -p no:playwright tests/test_pinnacle_closing_capture.py -q`
-> 27 passed. Two new tests cover 0-row and 2-row write paths and assert the
credit meter receives the spend in both.

## 2. T1 verified: picks-now intrabar gate in production

Run `Picks NOW Refresh` 49542205313 (2026-12-15T12:40Z, success):
- `STRONG_BUY: 0`
- `[merge_model_picks] gated TLT/SGOV/BND: class_intrabar_below_bar(BOND n=43 wr=7% pf=0.293)`
- `merged 3 new picks (3 demoted by the class gate)`

First post-gate run 49482038964 (06:46Z) and second 49542205313 (12:40Z) both
clean. T1 closed.

## 3. Repo state verified against GitHub (2026-12-15 ~15:45Z)

Open PRs = 5 (review listed 4; #2360 appeared 15:41Z):
- #2359 numpy>=2.0.2 for pandas 3.1.2 — MERGEABLE, checks: 1 pending, 2 pass, gitleaks pass.
- #2358 same change — duplicate of #2359, do not merge.
- #2357 pandas 2.x rollback — CONFLICTING; fallback only.
- #2278 actions/upload-artifact 6->7 — checks pending.
- #2360 fix(noop) for #2336 + #2339 (`value_screener_weekly`, `weekly_score_quartile_spread`) — new, covers two items the review put in Phase 3.

Open issues = 30 (review captured 24; missing from it: #2355 strategy-exploration
panel-freshness, #2290 streamers SQL-injection rows, #2289 CI deploy health
watchdog, #2264 fc-api deploy, #2256 GHA failure digest, #2214 db-sync mirror creds).

Already changed on main since the review was written:
- `audit_dashboard/check_top_picks_outcome.py` line 21 now has `import importlib.util, types` (#2306 part 1).
- `pinnacle_closing_capture.py` DEFAULT_SPORTS already restricted to `("basketball_nba", "icehockey_nhl")`, so the wncaab false-red is gone.

## 4. Plan v4: added Workstream W — workflow truthfulness

The review's theme is the dominant repo failure: **cron reports green but produces
nothing useful** (silent failures, discarded output, gitignored data, hardcoded
fixtures, missing auth/env).

W0 (today): merge #2359 when the last check is green; close #2358; close #2356;
keep #2357 parked. Merge #2278 when green. Review #2360 diff before merge.
Merging is the owner's call — this agent does not push other authors' commits.
W1 (P0): #2303 credit meter — FIXED here.
W2 (P1): #2327 STOCK_PICKS_WRITER_ENABLED (set repo variable or dispatch with commit=true; owner decision).
W3 (P1): auth/data wiring batch: #2324, #2319, #2300, #2302.
W4 (P1): never-load-real-data batch: #2326, #2323, #2321, #2318.
W5 (P2): logic/math/config: #2309, #2306 (rest: Binance 451 + swallowed error), #2297, #2293, #2292, #2330.
W6 (P2): commit/publish + stale snapshots: #2313, #2304, #2339/#2336 (via #2360), #2315, #2316.
W7: remaining untriaged: #2355, #2290, #2289, #2264, #2256, #2214.
Rule: after each fix, re-run the workflow and confirm it is either honestly green
with real output, or honestly red. No "green but no-op" allowed.

Plan v3 (T1-T8) remains in force; T1 is closed as of this doc.
