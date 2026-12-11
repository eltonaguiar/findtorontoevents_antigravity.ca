# `Sports Betting Odds Refresh`: annotations that were never annotations, on a pipeline frozen since May

## What the workflow is

Schedule **commented out** on 2026-11-28 ("sports betting is scrapped... its 17 tables were dropped") with
`workflow_dispatch` kept as the revival path. So it costs nothing per day - the risk is what a revival attempt sees.

## Measured against the live API, 2026-12-10

| endpoint | result |
|---|---|
| `sports_odds.php?action=sports` | `ok:true`, **13/13 active sports** |
| `sports_odds.php?action=credit_usage` | `ok:true`, **monthly_used 0/500** |
| `sports_bets.php?action=dashboard` | `ok:true`, bankroll **$1,061.20** (+$61.20), 42 bets, W9 L16, WR 36%, ROI 23.44% |
| `sports_picks.php?action=today` | `ok:true`, **last_updated 2026-05-16** |

So the pipeline answers, has never fetched an odd this month, and its picks are **208 days old**. A revival
dispatch produced ~60 green no-op steps and a job summary that looked healthy.

## Two defects in the one step that could have said so

```yaml
- name: Pipeline freshness summary
  if: always()
  continue-on-error: true
  run: |
    ...
    python3 - <<'PY' >> "$GITHUB_STEP_SUMMARY"
    ...
    print("> ::error:: **THE_ODDS_API_KEY unauthorized.**")
```

1. **The heredoc's stdout was redirected into `$GITHUB_STEP_SUMMARY`**, so a printed `::error::` went into a
   markdown file and could never become an annotation. The "annotations" were blockquotes.
2. `continue-on-error: true` meant nothing could fail anyway.

## Fix

The step now prints annotations on stdout and writes the summary separately, drops `continue-on-error`, and
distinguishes three states:

| condition | outcome |
|---|---|
| picks `>= 30` days old | `::error title=sports pipeline frozen::…` + **exit 1** |
| picks `2-29` days old | `::warning::` |
| Odds API credits `0/limit` | `::warning title=no odds fetched::` |
| probe unauthorized | `::error title=Odds API unauthorized::` + exit 1 |

The two other gate-shaped steps in the job - `Check active sports` and `Credit usage check` - were unmasked too:
`continue-on-error`, `|| true` and `|| echo` removed, an `else: sys.exit(1)` branch added to each. Both endpoints
answer `ok:true` today, so they can only fail on a real API error, and an unreadable credit meter is exactly what
you want to hear about before a scraper run spends budget.

## Verified

Each step's shell block was executed under bash with a stubbed `curl`:

| case | Check active sports | Credit usage check |
|---|---|---|
| `ok:true` | 0 | 0 (+ `0/500` warning) |
| `ok:false` | **1** `::error::sports endpoint failed` | **1** `::error::credit_usage endpoint failed` |
| `<html>502</html>` | **1** unparseable JSON | **1** unparseable JSON |
| empty body | **1** unparseable JSON | **1** unparseable JSON |

The freshness step was run against five payload shapes: live-frozen -> rc 1 with `sports pipeline frozen … 208 days
ago`; fresh -> rc 0 clean; no `last_updated` -> rc 0 with a warning; unauthorized -> rc 1; 5 days stale -> rc 0 with a
stale warning.

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 15 | **13** |
| blocking violations | 22 | **20** |
| aggregate score | 97.3 | **97.4** |

`--check` against the pre-change baseline: `0 NEW`, then regenerated 22 -> 20.

## The financial reading

Bankroll $1,061.20 on 42 bets is **+6.1%**, and the dashboard's `ROI 23.44%` sits beside a **36% win rate** (9W/16L).
Both can be true only on long-odds bets, and both rest on **25 decided bets** frozen since 2026-05-16. It is not a
track record; it is a snapshot of a paused experiment, and the step now says so out loud instead of rendering green.
