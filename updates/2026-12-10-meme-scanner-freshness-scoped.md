# meme-scanner-v2: one step made 176 runs/day red, and its own stats say the scanner loses money

## The shape

`meme-scanner-v2` has three crons totalling **176 runs/day**:

| cron | runs/day | what it does |
|---|---|---|
| `6-59/10 * * * *` | 144 | scans |
| `28 */3 * * *` | 8 | resolves past signals + records a daily snapshot |
| `29 * * * *` | 24 | deploys the PHP + health-checks |

The last step, `Print stats`, runs on **`if: always()`** - every trigger - and it ended with:

```python
if freshness != 'fresh':
    print('::error:: data_freshness is not fresh - the scanner is not updating')
    sys.exit(1)
```

So a staleness condition failed **all 176 runs a day**, including the 24 deploy/health runs and the 8 resolve/snapshot runs,
none of which scan and none of which can make the data fresher. Twelve of the last twelve runs were red, and every one of
them was red for a reason belonging to a different trigger.

## What the step printed while failing

```
Total Signals: 153
Win Rate: 4.6%
Avg P&L: -0.434372549019608%
Unique Pairs: 33
Total Scans: 130
Data Freshness: CRITICAL
```

Run `48458071182`, 2026-12-10T02:39Z.

## The change

The verdict is scoped to the trigger that can be blamed. `TRIGGER: ${{ github.event.schedule }}` is passed into the step:

- trigger `6-59/10 …` (this run scanned) -> `::error::` + exit 1, unchanged.
- any other trigger -> `::warning title=meme scanner data stale::` and exit 0.

Verified by extracting the step's Python and running it against a stale payload:

| trigger | exit | output |
|---|---|---|
| `workflow_dispatch` | 0 | `::warning ... data_freshness is CRITICAL; not failing this run` |
| `6-59/10 * * * *` | 1 | `::error:: data_freshness is not fresh` |
| `29 * * * *` | 0 | `::warning ...` |
| `28 */3 * * *` | 0 | `::warning ...` |

(My first attempt at this test was invalid: the regex grabbed the *scan* step's Python instead of the stats block, and left
shell `\"` escapes in place, so every case "failed". Recorded because it looked like the patch was broken when the test
was.)

## What this does NOT fix, and the number that matters

`data_freshness` is still CRITICAL - the scanner runs and the server's data does not move. This change stops the noise from
hiding that; it does not make the scanner update.

And the statistics the step fetches are the real finding: **153 signals, 4.6% win rate, -0.434% average P&L.** A 4.6% win
rate over 153 signals is not a losing streak; it is the wrong sign of result. Before anyone spends more time on the
freshness path, the question is whether this scanner should run 144 times a day at all - or be retired.
