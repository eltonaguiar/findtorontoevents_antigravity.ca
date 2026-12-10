# The sports odds refresh ran green for ten weeks while writing nothing

**Date:** 2026-12-10 · closes the "why" of #1972

## Evidence

`sports-betting-refresh.yml` is the writer for `lm_sports_odds`. Its **last successful scheduled run**
was 2026-11-16T00:20Z (run 43779773270). That run's runtime output contains:

```
Error: missing THE_ODDS_API_KEY and ODDS_API_IO_KEY
Error: unauthorized
```

and the job concluded **success**. Meanwhile a read-only probe against the database shows
`lm_sports_odds` holds 54,965 rows but `MAX(commence_time) = 2026-09-07` — no new odds for roughly ten
weeks before the workflow was switched off.

## Why it was invisible

Two layers, both in the same step:

1. `continue-on-error: true` on the fetch step
2. the error branch was `print(f'Error: ...')` — a message, not a failure — and the line ended with
   `|| echo "Fetch: $RESULT"`, which turns any non-zero exit back into 0

So a vendor/auth error produced a green run with an "Error:" line buried in the log.

## Change

- the error branch now emits `::error title=odds fetch failed::<error>` and `raise SystemExit(1)`
- the trailing `|| echo "Fetch: $RESULT"` is removed so the exit status propagates
- `continue-on-error` is `false` for this step

A vendor or auth failure now fails the run instead of decorating it.

## Verification

- `yaml.safe_load` parses; the fetch step reports `continue-on-error: false`
- the embedded python body compiles
- `bash -n` clean on the extracted step body

## Not done

The workflow itself stays `disabled_manually` with its `schedule:` commented out — that is a deliberate
decision recorded in the file ("re-enable the schedule only after the tables and the PHP endpoints exist
again"). Reviving it is an owner call; and the API key (`THE_ODDS_API_KEY` / `ODDS_API_IO_KEY`) has to
exist on the host first, or a revival will now fail loudly instead of silently.
