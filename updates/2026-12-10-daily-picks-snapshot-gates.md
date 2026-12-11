# `Daily Picks Snapshot` (score 25/100, the repo's worst): three verify steps that could not fail

## What was wrong

Steps 2-4 of `daily-picks-snapshot.yml` each had the three-mask combination:

```yaml
- name: Verify crypto picks
  continue-on-error: true            # layer 1
  run: |
    RESULT=$(curl -s .../daily_picks.php?action=crypto) || true
    echo "$RESULT" | python3 -c "
    ...
    if d.get('ok'):                  # layer 3: no else branch, returns 0 on ok:false
        ...
    " || echo "Crypto: $RESULT"      # layer 2: replaces the exit code with echo's 0
```

Step 1 in the same file was already correct, so the file disagreed with itself.

## The negative proof

Each step's block was extracted and executed under bash with a stubbed `curl` serving five canned bodies:

| case | before (all three steps) | after |
|---|---|---|
| `ok:true` + rows | 0 | **0** |
| `ok:true`, 0 rows | 0 | **0 + `::warning::`** |
| `ok:false` + error | 0 | **1 + `::error::`** |
| empty body | 0 | **1 + `::error::`** |
| `<html>502 Bad Gateway</html>` | **0** | **1 + `::error::`** |

Before: every failure shape, including a 502 HTML page served in place of JSON, reported success.

## The latent crash the masks were hiding

With the masks removed the wins step failed on *valid* data. Its print did a hard subscript:

```python
print(f'  {w["symbol"]:10s} ... {w["algorithm"]}')
```

A win row without an `algorithm` key raised `KeyError` and killed the whole check. Under `continue-on-error`
plus `|| echo` that had always looked like a pass. Now every field is read with `.get(default)` and numbers are
coerced with `float(... or 0)`, so one malformed row degrades the print instead of failing the gate.

## Threshold choice, stated

The gate fails on the **API contract** (`ok:false`, transport failure, unparseable body) and only *warns* on
`ok:true` with zero rows. Measured live before choosing: `action=crypto` returned 3 picks, `momentum` 15,
`wins` **0**. Failing on zero would have reddened the workflow on the day it landed, and a quiet week is not a
broken build. Zero wins over 7 days is worth a warning, not a build break.

## Result

| | before | after |
|---|---|---|
| Q7 findings (repo) | 21 | **18** |
| blocking violations | 28 | **25** |
| aggregate score | 96.9 | **97.1** |
| `Daily Picks Snapshot` score | 25 | see the run |

`--check` against the pre-change baseline returned `0 NEW`, so removing three findings masks nothing; the
baseline was then regenerated 28 -> 25. All four steps were executed locally in all five response shapes
before push - 20/20 cells as expected.
