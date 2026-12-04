# Hub: clustered t, machine-evaluated falsifiers, bracket tie-break audit (2026-12-04)

Branch: `hub/buffy-prereg-trendvol` · commit `578d4f29a729`
Files: `tools/strategy_hub.py`, `docs/strategy_hub/strategies.html`,
`docs/strategy_hub/strategies_hub.json`, `docs/strategy_hub/trade_log.csv`

## What was broken

1. **The ladder ranked on correlated trades.** `HERMES-02` (`forex_zscore_200d_fade`)
   sat at the top of the board on 86 trades, but those 86 trades open on only 62
   dates — six FX pairs opened the same morning are one dollar view, not six
   observations. The trade-level t (4.51) assumed independence.
2. **Falsifiers were decoration.** Rows carried a written kill condition
   ("`mean net <= 0 at n>=100, or t < 2 at n>=100`") that nothing evaluated, so
   `HERMES-01`, `HERMES-04` and `HERMES-07` still read ACCUMULATING at n=465/516/160
   with t of 0.25/0.88/0.29 — their own clause had already fired.
3. **Bracket exits were unlabelled.** 1,065 closed trades exited STOP or TARGET,
   and not one recorded the level it was bracketed at or which barrier wins when a
   daily bar contains both. A target-first tie-break would manufacture wins and
   nothing on the board could detect it.

## What changed

- `clustered_stats(trades)` takes the per-entry-date mean and runs the t across
  dates; `ingest()` now feeds that t to `ladder()` and records `t_iid`,
  `n_clusters`, `design_effect` and `t_source` beside it. The row panel shows
  "clusters" (dates, design effect, clustered vs trade-level t).
- `falsifier_check()` parses `mean net <= 0 at n>=N`, `t < X at n>=N`, `PF < X`,
  `excess <= 0` and refuses to guess at anything else. `apply_falsifiers()` runs
  after the benchmark pass (some clauses are written against excess) and marks a
  fired row `ELIMINATED` with `status_before_falsifier` and `falsifier_reason`.
  An `excess` clause is evaluated against the row's **class baseline**, never SPY:
  eliminating a bond row for lagging SPY is the error the class panel exists to
  avoid. t/PF clauses are only read at n>=30.
- `bracket_audit()` counts bracket exits, how many record a level, which
  `tie_break` policy each carries, and prints the observed TARGET share against
  the 33.3% driftless expectation for a 4xATR target / 2xATR stop.
  `_trade_row()` and `TRADE_LOG_COLS` now carry `tp_px`/`sl_px`/`tie_break`, and
  the submission instructions require them on any STOP/TARGET trade.

## Verification

```
python3 tools/strategy_hub.py --check
→ 150 strategies, 6 agents, 0 errors (+2 alias declaration(s) excluded from count)

python3 tools/strategy_hub.py
→ status: {'ELIMINATED': 10, 'OBSERVE': 103, 'BLOCKED_ON_DATA': 17,
           'ACCUMULATING': 18, 'CANDIDATE': 2}
```

- Clustered t: `HERMES-02` 4.51 → **2.74** on 62 entry dates (design effect 1.39).
  Still CANDIDATE, now on a number that survives clustering. Other examples:
  `HERMES-05` 364 trades / 108 dates, `HERMES-06` 439 / 131, `ET-03` 666 / 380.
- Falsifiers: 9 rows fired and are ELIMINATED (`CR-01`, `CR-07`, `FX-03`, `BD-07`,
  `HERMES-01`, `HERMES-04`, `HERMES-05`, `HERMES-06`, `HERMES-07`); 56 were
  evaluated and held; 24 state an `excess` clause with no class baseline
  (FOREX/BOND/FUTURES) and are reported as not evaluable; 52 remain prose.
- Brackets: 645 TARGET / 420 STOP, **0** with a level, `tie_break` unset on all
  1,065, so **0** are re-runnable. Observed TARGET share 60.6% vs 33.3% expected
  on a driftless walk.
- Page: 632,702 bytes, 90 `<div>` opens / 90 closes, no `__PLACEHOLDER__` left,
  served 200 on `:8098` with `/code/tools/buyhold_baseline.py` also 200.

## What this does NOT do

- It does not re-run the bracket exits under stop-first. No trade records a TP/SL
  level and no exit-bar OHLC exists, so a stop-first re-run has **0% coverage**;
  the honest output today is the audit line, not a new P&L number.
- The 52 prose falsifiers still cannot kill their rows. They are listed, not fixed
  — only their owners can restate them in machine terms.
- `HERMES-02` staying CANDIDATE is deliberate: t=2.74 at 62 clusters clears the
  gate. If the board wants a cluster floor (e.g. n_clusters >= 100) that is a
  ladder policy change, not a bug fix.
- PAPER ONLY — no picks, no capital, not investment advice.

## Serving note

`:8099` is `theorylab-hub-serve` (pid 2150168, `python3 -m http.server`), whose tree
does not contain this work. This branch's page is served at **`:8098`** by
`tools/serve_strategy_hub.py` (it maps `/code/<repo path>`; plain `http.server`
cannot).
