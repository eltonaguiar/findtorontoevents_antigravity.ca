# Super mutations published 5-week-old prices as today's entry

**Date:** 2026-12-11
**Found by:** the first live run of `.github/workflows/genome-price-integrity-guard.yml`
**Files:** `genome/mutation_lab/super_mutations.py`, `tests/test_super_mutation_live_price.py`, `.github/workflows/genome-price-integrity-guard.yml`

## What was broken

`genome/data/mutation_lab_picks.json` carried 13 picks written in a single run
(`2026-12-11T12:53:53Z`, rows 0.2 s apart). Nine matched the 4h bar close at their own
timestamp to within 0.1 %. Four did not:

| symbol | entry | bar close at timestamp | dev | bars stale | strategy |
|---|---|---|---|---|---|
| BTCUSDT | 76368.25 | 46744.02 | +63.4 % | 215 | `regime_filtered_obv_divergence` |
| ETHUSDT | 2273.41 | 1450.83 | +56.7 % | 234 | `regime_filtered_obv_divergence` |
| SOLUSDT | 90.22 | 57.43 | +57.1 % | 216 | `regime_filtered_obv_divergence` |
| SOLUSDT | 60.71 | 57.43 | +5.7 % | 13 | `drawdown_keltner_recovery` |

The cause is one pattern shared by all eight super mutation strategies:

```python
for i in range(55, len(df)):
    ...
    if not (obv_rising and price_flat_or_down):
        continue
    signals.append(_base_signal(..., cur_close, ...))   # cur_close = _close.iloc[i]
    break            # <-- first historical bar that matched, not the latest bar
```

`_base_signal()` stamps `timestamp = datetime.now(timezone.utc)`. A backtest scan that
stops at the first match is correct; labelling that match as a live entry *now* is not.
The pick's timestamp described the run, its price described a bar up to 39 days old.
`regime_filtered_obv_divergence` fires on rare condition clusters, so its first match sat
215+ bars back; `drawdown_keltner_recovery` matched 13 bars back.

This is the same defect class as the mega-mutation one fixed earlier today
(`updates/2026-12-11-mega-mutation-stale-price-fix.md`): a price from the wrong bar under
a current timestamp. There the bar order was reversed; here the loop simply stopped early.

## What changed

One gate at the place every strategy passes through, `run_all_super_mutations()`, rather
than eight edits to eight loops:

```python
last_close = float(df["Close"].iloc[-1]) if df is not None and len(df) else 0.0
...
live = [s for s in signals if _fired_on_latest_bar(s, last_close)]
```

A signal that fired on the final bar has `entry_price == that bar's close`, so the price
test *is* the bar test — no need to thread bar indices through the signal dict.
`LIVE_PRICE_TOLERANCE = 0.01` (1 %) absorbs the 8-decimal rounding in `_base_signal`;
the observed defects were 5.7 %–63.4 % off, so the separation is wide. Dropped signals are
logged with a count, so a silent zero-signal day is distinguishable from a filtered one.

`_fired_on_latest_bar()` fails closed: a non-numeric, zero, or negative entry, or an
unknown last close, is rejected rather than admitted.

## Verification

```
python3 -m pytest tests/test_mega_mutation_kline_order.py \
                 tests/test_genome_price_integrity.py \
                 tests/test_super_mutation_live_price.py -q   -> 27 passed
```

Tests pin the four real rows above by value, the collect-through path (stale dropped,
live kept, an exploding strategy still isolated), and the fail-closed cases.

Live check on 300 fresh 4h bars after the change — every surviving signal sits exactly on
the latest close:

```
BTCUSDT: last_close=46815.77 signals=1   multi_system_conviction_filter entry=46815.77 dev=+0.000%
ETHUSDT: last_close=1452.52  signals=0
SOLUSDT: last_close=57.51    signals=1   multi_system_conviction_filter entry=57.51     dev=+0.000%
```

Before the change the same call returned `regime_filtered_obv_divergence` on all three
symbols with prices from months earlier.

## Regenerating the ledger

The committed file still held the four stale rows, so it was rebuilt by its own producer
rather than hand-edited — editing a ledger to match its own guard is the failure mode this
exercise exists to prevent.

`mutation-lab.yml` was dispatched (run `48792908229`). Its mutate stages succeeded and its
promote stage succeeded, but the **commit** step died on blobless-fetch timeouts
(`blobless fetch of origin/main failed after 120s`, `rc=124`, no integrate strategy left) —
the push race that afflicts every bot workflow on this repo, not a problem with the code.
The artifacts were downloaded from that run and the same command was replayed locally:

```
python -m genome.mutation_lab.promoter \
  --results-dir mutation_results --output genome/data/mutation_lab_picks.json

WARNING [super_mutation] SOLUSDT regime_filtered_obv_divergence: dropped 1 stale signal(s)
WARNING [super_mutation] SOLUSDT drawdown_keltner_recovery:   dropped 1 stale signal(s)
PROMOTE: Total live picks: 9
```

The two drops are exactly the observed defect. The rebuilt ledger, swept by the guard:

```
mutation_lab_picks.json   4h   9 rows   100.0% within 1%   mad 0.02%   off 0   TOO_FEW_ROWS
0 ledger(s) hold prices that are not the market price at their timestamp.
0 NEW defective ledger(s)                                                    exit 0
```

13 picks became 9: the four stale ones are gone, not repriced, because a signal that fired
weeks ago was never actionable. 9 rows is below the guard's 10-row judgment floor, so this
ledger now reads `TOO_FEW_ROWS` instead of carrying a verdict. That is the honest state and
the threshold was not lowered to dress it up.

## Not done

- The strategies still emit at most one signal per symbol per strategy per run, and only
  when the live bar qualifies, so some runs will produce zero super mutation picks. That is
  the intended behaviour, not a regression to fix.
- The underlying loop shape is unchanged: the strategies still scan from bar 55 and stop at
  the first match. That is what a backtest wants. Emitting only when the match is the latest
  bar means these strategies will legitimately produce fewer live picks than before — the
  correct number, not a regression.
