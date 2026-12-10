# `SEC EDGAR`: the conviction check read a key the endpoint does not return

## Two defects in four lines

```yaml
- name: Check conviction picks (multi-fund overlap)
  continue-on-error: true
  run: |
    RESULT=$(curl -s .../sec_edgar.php?action=conviction_picks) || true
    echo "$RESULT" | python3 -c "
    ...
    if d.get('ok'):
        picks = d.get('picks', [])
        print(f'  Multi-fund overlap stocks: {len(picks)}')
    " || echo "Conviction: $RESULT"
```

1. **Wrong key.** The endpoint returns `conviction_picks` (with `count` and `filing_quarter`). The step read `picks`,
   which is always absent - so it printed **0** no matter what the API held, and the `for p in picks[:5]` loop never ran.
2. **Three masks and no else branch.** `continue-on-error`, `|| true` on the curl, `|| echo` on the pipeline; `ok:false`
   printed nothing and exited 0.

## Measured live, 2026-12-10

```
HTTP 200  ok=True  filing_quarter=Q3-2026  count=0  conviction_picks=[]
```

So the key mismatch is real *and* the data is genuinely empty for the quarter - the 13F overlap produced nothing, which
is itself the finding. With the old code, an empty list and a populated list were indistinguishable from the log.

## Fix

- reads `conviction_picks` with a `picks` fallback (older responses)
- prints the `filing_quarter` alongside the count
- **empty result -> `::warning`** naming the quarter. An empty quarter is a data condition, not a failed step, and a red
  weekly build for it would be noise; the warning makes it visible in the run page.
- `ok:false` -> `::error` + exit 1; non-JSON body -> `::error` + exit 1
- `continue-on-error`, `|| true` and `|| echo` all removed

## Verified (stubbed `curl`, six shapes)

| response | exit | output |
|---|---|---|
| ok, 2 picks | 0 | `Quarter: Q3-2026  Multi-fund overlap stocks: 2` |
| ok, 0 picks | 0 | same + `::warning title=conviction picks empty` |
| legacy `picks` array | 0 | `Multi-fund overlap stocks: 1` |
| `ok:false` | **1** | `::error::conviction_picks reported ok=false: no 13F data` |
| `<html>502</html>` | **1** | `::error::conviction_picks did not return JSON` |
| empty body | **1** | same |

## The financial reading

`filing_quarter Q3-2026, count 0` means the multi-fund-overlap signal is producing **no conviction picks** this quarter.
Whatever consensus screen was supposed to fire has produced nothing - and until this change the log said
`Multi-fund overlap stocks: 0` because it was reading the wrong field, so nobody could tell whether that zero was real.
It is.

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 4 | **3** |
| blocking violations | 11 | **10** |
| aggregate score | 97.9 | 98.0 |
