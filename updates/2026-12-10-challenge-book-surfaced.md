# The repo's only cost-inclusive forward test was invisible — and it says the strategy loses 40%

## The book

`realtime-challenge` is a live paper book: every 15 minutes it marks open positions against Binance prices, closes
anything that hit TP/SL/time, opens new slots and commits the ledger. It has been running since **2026-11-22**, and
`data/realtime_challenge/buffy_summary.json` on `main` at 2026-12-10T04:24Z reads:

| metric | value |
|---|---|
| book | $10,000 |
| **closed trades** | **539** |
| open | 2 |
| **win rate** | **36.2%** |
| **net PnL** | **-$4,038.28** |
| **return on book** | **-40.383%** |
| mean net / trade | -0.2247% |
| exits | TARGET 163 · STOP 247 · TIME 129 |

Rules: 5m timeframe, TP 0.6%, SL 0.4%, 60-minute time stop, **10 bps fee + 2 bps slippage per side**, 3 slots.

## Reconstructed from the 539 rows, not from the summary

| exit | n | mean net | win % |
|---|---|---|---|
| STOP | 247 | **-0.6398%** | 0.0 |
| TARGET | 163 | **+0.3598%** | 100.0 |
| TIME | 129 | **-0.1684%** | 24.8 |
| **all** | **539** | **-0.2247%** | **36.18%** |

median -0.4083%, stdev 0.4404.

## Why it loses, in one line of arithmetic

Round-trip cost is `2 x (10 + 2) bps = 0.24%`.

- net mean **-0.2247%** + 0.24% cost = **gross mean +0.0153%**
- the gross edge is **+0.015% per trade** — indistinguishable from zero at n=539 (stdev 0.44%, so the standard error
  of the mean is 0.019%, i.e. the "edge" is under one standard error)
- the cost is **15.7x** the gross edge

Break-even win rate with TP 0.6% / SL 0.4% and 0.24% round-trip cost:

```
(sl + cost) / (tp + sl) = (0.004 + 0.0024) / 0.010 = 64.0%
```

**It needs 64% and it has 36.2%.** The gap is not a tuning problem; at this TP/SL geometry on a 5-minute chart the
cost alone consumes the entire payoff of a win (0.24% of 0.60% = 40% of the target).

Note the STOP mean (-0.6398%) is 0.24% worse than the -0.4% stop, and the TARGET mean (+0.3598%) is 0.24% better than
nothing - the same 0.24% cost, on both sides, exactly where the ledger says it should be.

## The defect this exposed

`buffy_summary.json` was **read by no file in the repo** (a repo-wide grep for `buffy_summary` returns 0 hits) and shown
on no page. The most honest performance measurement the project owns - 539 trades, net of fees and slippage - was being
written ~90 times a day into a file nobody opened.

Fix: the cycle step now appends the book to `$GITHUB_STEP_SUMMARY`, so the track record is one click from the run.

## Verified

The heredoc was extracted and executed against the real `buffy_summary.json` from `main`: rc 0, and the rendered table
matches the source (`539` / `36.2%` / `-$4,038.28` / `-40.383%` / `TARGET 163, STOP 247, TIME 129`). A missing summary
file yields a `::warning` and rc 0 rather than a crash.
