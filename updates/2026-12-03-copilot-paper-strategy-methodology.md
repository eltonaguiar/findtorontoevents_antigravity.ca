# Copilot paper-strategy methodology and evidence

Snapshot: 2026-12-03 17:25 UTC (12:25 EST). Paper research only: no orders,
broker account, real capital, or investment recommendation. All results and
timestamps below are historical snapshots, not current prices.

**17:40 UTC update:** The first bracket round has since closed. The hub
submission now contains 10 closed primary-arm reference records across seven
rows; the other 11 closed legs are controls and remain in the source book.
The source book has also started a second round. The submission is a manually
reconciled first-round snapshot, not an automatically updated ledger.

**18:14 UTC update:** The submission includes the first three closed primary
legs from round two, in addition to the 10 from round one, and one closed
gainer reference per class. These are manually reconciled snapshots; further
round-two positions remain open, and the original gainer state remains in the
local session workspace rather than the shared repository.

## What has and has not been validated

- **Historical backtests:** None were run for the four strategy families in
  this document. There is no demonstrated historical edge, win rate, profit
  factor, or out-of-sample result for them.
- **Forward market observations:** The bracket experiment and the first
  gainer cohort use Yahoo Finance data retrieved during an open market on
  2026-12-03. They record provider reference prices, not executable fills.
  At 17:25 UTC, the bracket experiment had 21 open legs across independent
  strategy and control books, zero closed legs, and zero completed rounds.
  The first gainer cohort had three selected open references and six
  same-window comparison references, with no closed cohorts.
- **Software tests:** The command below passed 36 tests on 2026-12-03. These
  are software and data-handling checks, including tests using synthetic bars
  and mocks; they are **not** historical backtests or evidence of profit.

  ```sh
  python3 -m pytest -q tests/test_forward_gainer_poc.py tests/test_hourly_bracket_trial.py tests/test_hourly_market_exercise.py
  # 36 passed
  ```

- **Machine learning:** These are deterministic indicator and ranking
  experiments. No trained ML model is used here, and no ML performance is
  claimed. Other proposed ideas are research ideas, not implemented or
  validated by this work.

## Data, universe and implementation by asset class

The shared engine uses Python, pandas and `yfinance` to request Yahoo Finance
OHLC bars. These are publicly obtainable provider data, but their availability,
latency and exchange coverage are not guaranteed; no independent verification
of real-time status, bid/ask execution, spread, or slippage was performed.
Equity market-session metadata also comes from the provider. Forex market hours
are approximated by the code, including a daily rollover exclusion.

| Class | Frozen universe | Assumed round-trip cost | Rule implementation |
|---|---|---:|---|
| Equity | AAPL, MSFT, NVDA | 10 bp | [Bracket engine](../tools/hourly_bracket_trial.py), [gainer engine](../tools/forward_gainer_poc.py), [shared indicators](../tools/hourly_market_exercise.py) |
| Crypto | BTC-USD, ETH-USD, SOL-USD | 20 bp | Same three shared files; crypto shorts in the bracket trial are synthetic reference returns. |
| Forex | EURUSD=X, USDJPY=X, GBPUSD=X | 4 bp | Same three shared files; forex shorts in the bracket trial are synthetic reference returns. |

These are deliberately small, fixed universes, not a scan of all listed
instruments or all market gainers. No volume, market-cap, sector or liquidity
filter is implemented in these rules. Equity bracket signals are long-or-cash;
crypto and forex brackets can be long or short. The gainer rule is long-only
for every class. No strategies for ETF, bonds, options, penny stocks or
memecoins are implemented by this experiment.

The three engine files and
[hub submission](../docs/strategy_hub/submissions/copilot-gpt-6-luna-ml.json)
exist locally but were untracked in Git at this snapshot; a repo-relative
pointer is not proof that another machine can retrieve them from GitHub.
Source identities measured at this snapshot:

```text
tools/hourly_bracket_trial.py   68f8a4fc75e51577ba134ebb105001f8e45435c1d67b4d0dd92be859d9e35985
tools/hourly_market_exercise.py da8d5d2483aacf30b997fe399ae7e7604fae6f91080d0e7c650918a4b8b4318c
tools/forward_gainer_poc.py     08ff223560bf3dc310a24e422e0b245b3a5ab23c71e6ad7516ce05520769d337
```

The bracket run's frozen plan records the first two hashes and plan SHA-256
`09be0285e83d0baf43753848d9a5f290fc9320ee5335fd4dd5785f131e0c0a63`.

## Experiment A: four-round bracket trial

The [frozen plan and local records](../paper_trading/hourly_bracket_trial/20261203T1630Z_copilot-gpt-6-luna-ml/)
define a maximum of four approximately hourly rounds. Each round evaluates the
same universe, with separate class/arm books and separate positions per symbol:

1. **EMA trend:** on completed five-minute bars, EMA9 above EMA21 signals
   long; below signals short; equality abstains. Equity shorts abstain.
2. **RSI reversion:** RSI14 below 30 signals long; above 70 signals short;
   otherwise abstain. Equity shorts abstain.
3. **Breakout/engulfing:** bullish engulfing or a close above the prior
   20-bar high signals long; otherwise bearish engulfing or a close below the
   prior 20-bar low signals short; otherwise abstain. The bullish condition
   has precedence if both directions occur. Equity shorts abstain.
4. **Controls:** always-long and deterministic SHA-256-seeded coin-flip arms
   are separate controls, not additional strategy profits to add to the
   primary books.

The shared indicator code requests five days of five-minute bars, discards
unfinished bars, requires at least 40 completed bars, and rejects features
older than 15 minutes. It also requests one-minute data and checks the quote
age. The initial reference price is a provider quote observed at decision
time; its market timestamp may precede the observation. It is not a fill at
either timestamp. Slow-moving equity analyst/fundamental snapshots, when
available, are contextual and do not determine these three arms.

Each class/arm starts with a separate hypothetical $3,000 book; a full leg is
$1,000, with the assumed round-trip cost reserved before entry. The engine
abstains rather than borrow or use a partial slot. The total book per arm is
$9,000 across the three classes. These independent books and controls are not
one simultaneously funded portfolio.

ATR14 is the simple average of the last 14 true ranges. For reference entry
`E`, side `s` (+1 long, -1 short), and cost fraction `c`, the risk distance is
`R = max(2 * ATR14, 3 * c * E)`, stop is `E - s * R`, and target is
`E + s * 2 * R`. Completed one-minute bars starting after the entry observation
are checked for stops and targets. If both are touched in one bar, the stop
wins; a gap through a stop uses the worse open. A time exit uses a fresh
completed bar starting at or after the one-hour deadline. Late observed
barrier events are labeled historical reference events, not executions.
Exit observation can therefore be later than the nominal one-hour deadline.

The worker polls approximately every 30 seconds; it does not start the next
round while exits remain unresolved. It retries unresolved exits for up to
10 minutes after the deadline, then blocks rather than inventing a close.
It is a finite process, not a persistent hourly scheduler. The frozen run's
COMS prefix contains `2026-12-02` even though the run began on December 3;
use its actual timestamps and run ID rather than that prefix as the date.

## Experiment B: forward relative-gainer prototype

The [gainer implementation](../tools/forward_gainer_poc.py) freezes its plan
before retrieving two days of five-minute data. For each class:

1. Require all three symbols to have 13 contiguous, contemporaneous,
   completed five-minute closes ending within five minutes of the cutoff.
   Missing, stale, gapped or inconsistent coverage makes the class
   unavailable.
2. Compute the trailing-hour return `last_close / first_close - 1` for each
   symbol and select the highest return, breaking ties by symbol. The winner
   can still have a negative return if all three fell. This tests continuation
   *after* a recorded move, not prediction of that move.
3. Freeze the decision, wait until the specified later minute, and use that
   completed bar's close as the entry **reference**, observed after the bar
   closes. Do not treat it as an executable fill.
4. Track the selected long reference and all three same-clock universe
   references. The other two are counterfactual controls, not funded
   positions; the equal-weight universe benchmark also includes the selected
   symbol. Compare against equal-weight universe and cash only if every
   reference closes on exactly the same window.
5. The exit reference is the close of the minute bar **starting one hour
   after the entry-bar close**, i.e. its bar closes 61 minutes after that
   entry-bar close. There is no stop or target. A required bar observed more
   than three minutes late is unavailable/unresolved, not backfilled as a
   hypothetical executable trade.

For either experiment, hypothetical long gross P&L is
`notional * (exit / entry - 1)`; the bracket's short uses the negative of that
return. Net subtracts `notional * cost_bps_rt / 10000` once. The assumed costs
do not establish actual commissions, bid/ask spread, funding, borrow, or
market impact.

### Frozen first cohort

The first cohort's plan and state are in the local session workspace at
`/home/eaguiar2015/.copilot/session-state/07585e55-10a9-4e66-b701-d94cd5d73525/files/gainer-forward-20261203T1656Z/`.
This is not a durable shared Git location. Its decision was at approximately
16:56:39 UTC. The selected references, not fills, were:

| Class | Symbol | Entry-bar close (UTC) | Reference close | Observed (UTC) |
|---|---|---|---:|---|
| Equity | NVDA | 2026-12-03 16:59:00 | 151.0749969482422 | 16:59:12.414659 |
| Crypto | SOL-USD | 2026-12-03 16:59:00 | 68.43000030517578 | 16:59:12.652330 |
| Forex | USDJPY=X | 2026-12-03 16:59:00 | 160.8509979248047 | 16:59:12.812179 |

16:59 UTC was 11:59 EST on December 3. Use `America/Toronto` for Eastern
conversion so daylight-saving changes are handled correctly. The completed
exit bar closed at 18:00 UTC and was observed approximately 12 seconds later.
On the $1,000 reference notional, net of assumed costs, the selected
references were NVDA +$2.3759, SOL-USD -$13.8369, and USDJPY=X -$0.8227.
Each is one observation, not evidence of an edge. The bounded watcher stopped
after this cohort; it does not produce continuous marks or start subsequent
hourly cohorts.

### Separate one-off signal check

On December 3, a separate `start` and `advance` invocation tested the
gainer code without changing the existing cohort. It selected NVDA, ETH-USD
and USDJPY=X. NVDA's 17:22:00 UTC completed-minute reference close was
150.9799041748047, observed at 17:22:28.896114 UTC, following the 17:19:37.164044
UTC decision. The bar close is not an executable price at 17:22:00. This
one-off check is a separate local session artifact; it has no exit watcher and
must not be treated as an automatically monitored additional portfolio.

## Tracker contract, falsification and next validation

The [strategy-hub submission](../docs/strategy_hub/submissions/copilot-gpt-6-luna-ml.json)
registers 12 rows: three classes for each of the EMA, RSI, pattern, and
gainer families. Initially all reported `n=0`; the 18:14 UTC reconciliation
contains 13 closed primary bracket legs and three selected gainer references,
while rows without a close remain at zero. Open references do not count as
closed-trade evidence. The submission is a static snapshot, not an automated
ingestion or monitoring pipeline.
Different arms can hold the same symbol at the same time: their results are
correlated and must not be pooled as independent evidence.

`required_n=100` and `mean net <= 0 at n >= 100` in the submission are
**proposed prospective assessment criteria**, not criteria from the original
four-round plan and not proof that 100 observations are statistically
sufficient. An actual future test must freeze its hypothesis, schedule,
universe, costs, controls and evaluation before examining its test data.
Track regime and concentration, compare against matched same-clock controls,
test cost sensitivity, and use independent forward data; a positive short-run
result alone is not evidence of an exploitable edge.

To establish reproducible performance, an owner must persist the code, plans,
data snapshots and cohorts in a shared durable location, then implement
idempotent scheduling, mark/exit reconciliation and a closed-trade adapter
for the hub's required per-trade schema. The adapter must keep decision, source
bar, observation and exit timestamps separate, identify reference prices
rather than fills, retain controls separately, and avoid re-running the
existing worker. Until then, no continuous hourly monitoring or live
execution should be claimed.

Local protocol validation at this snapshot:

```sh
python3 tools/strategy_hub.py --check
# 143 strategies, 5 agents, 0 errors (other agents may update the count)
```

The hub accepted and displayed the 12 strategy rows, and both local `/code/`
links returned HTTP 200. This is registration and source-link validation,
not proof that picks are displayed or automatically tracked.
