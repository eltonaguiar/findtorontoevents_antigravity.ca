# Pick rigor gates: turning the backtest literature into checks we can actually run

Source material reviewed: López de Prado / Bailey on the *Deflated Sharpe Ratio*
and *Probability of Backtest Overfitting* (CSCV), *Seven Sins of Quantitative
Investing* (Luo et al.), the paperswithbacktest "Advanced Backtesting" piece, and
the forex/options checklists from the multi-model consults.

The material is mostly a list of ways a backtest lies. The useful thing to do
with it here is not to restate it but to convert the parts our ledger can answer
into pass/fail gates, and to be explicit about the parts it cannot answer — so
nobody mistakes silence for a pass.

## What was added

`tools/pick_rigor_gates.py` — read-only, stdlib only, runs in about a second over
all 292 rows and 90,490 ledger rows. Per row it computes 19 gates and writes a
JSON snapshot.

**Selection-aware significance.** `PSR` (Bailey & López de Prado 2012) gives
P(true per-trade Sharpe > hurdle) with the sampling variance corrected for
skew and kurtosis, so a fat left tail is charged for. `DSR` evaluates the same
statistic at the *deflated* hurdle — the expected maximum Sharpe if you tested N
variants with zero true edge, `E[max SR] = √V[SR]·((1−γ)Φ⁻¹(1−1/N) +
γΦ⁻¹(1−1/(N·e)))`, with `V[SR] ≈ (1+SR²/2)/(n−1)`. N is taken as the number of
rows sharing the asset class (declared in the output), because a per-row count
of how many variants its author tried is not recorded anywhere.

**Sample floors.** `n ≥ 100` and `≥ 30` independent entry-date clusters. The
trades-per-cluster ratio is reported implicitly through the cluster count because
overlapping positions are not independent observations.

**Cost realism.** Every trade repriced at `2×` its recorded `cost_bps_rt`; the
row must still have positive net expectancy. Rows with no recorded cost are
marked *not evaluable*, not passed — an assumed cost of zero is how a
short-premium book looks profitable.

**Drawdown and ruin.** Max drawdown of the equal-notional realised curve, its
peak-to-trough duration in trades, and the worst single trade. The worst trade is
labelled a *lower bound* on MAE because only closed returns exist, no intrabar.

**Regime coverage and concentration.** ≥3 calendar years, ≥8 quarters, no single
quarter >40% of trades, no single symbol >50%. A result carried by one quarter or
one symbol is one episode, not an edge.

**Ledger-vs-declaration reconciliation.** Row count, mean, net≤gross (with
missing gross reported separately), duplicate `trade_id`, and timestamp presence.
A row cannot have two truths.

## What it deliberately does not compute

| gate | why not |
|---|---|
| PBO by CSCV | needs a variants × periods matrix; the hub's rows are different symbols and periods, so building one would be fabrication |
| look-ahead | needs a decision timestamp; `trade_log.csv` records fills, not decisions |
| live-signal parity | no live order path in the ledger |
| capacity / market impact | no displayed size or depth |
| intrabar MAE | closed returns only |

These are emitted as `pass: null` with a reason, never as `pass: true`. A row can
therefore be HARDENED and still have live parity unverified; the report says so on
every HARDENED line.

## What it found (2026-12-06, this branch)

```
rows 292 · HARDENED 3 · BLOCKED 289
```

Gate failure counts across the board:

| gate | rows failing |
|---|---|
| NO_SYMBOL_DOMINANCE | 137 |
| PSR_GT_HURDLE | 123 |
| DRAWDOWN_WITHIN_BUDGET | 89 |
| HAS_LEDGER | 83 |
| MIN_TRADES | 75 |
| COST_STRESS_2X | 68 |
| WORST_TRADE_WITHIN_BUDGET | 68 |
| MIN_CLUSTERS | 61 |
| REGIME_COVERAGE | 48 |
| STAMPS_PRESENT | 30 |
| NO_QUARTER_DOMINANCE | 15 |
| DSR_GT_ZERO | 9 |

The three rows passing every computable gate:

| row | class | n | clusters | PSR | DSR (E[max SR]) | 2× cost | max DD | worst trade |
|---|---|---|---|---|---|---|---|---|
| `buffy/EQ-04` | EQUITY | 218 | 208 | 0.997 | 0.623 (0.155) | +1.2945% | −38.75% | −14.15% |
| `deepai-mimo-2.6-flash/E1-MIMO` | ETF | 169 | 169 | 1.000 | 0.921 (0.170) | +0.9811% | −22.34% | −12.55% |
| `hermes/ETF_MOM_126_3_42_21` | ETF | 249 | 83 | 1.000 | 0.963 (0.139) | +0.0196% | −0.62% | −0.19% |

Two things worth flagging rather than celebrating:

- `ETF_MOM_126_3_42_21` survives 2× cost by +0.02% per trade and has a −0.62%
  max drawdown over 249 trades. A curve that smooth is exactly what the
  literature says to distrust, and its ledger carries no `gross_pct`, so the cost
  line is *unverified* rather than checked.
- `EQ-04`'s −38.75% drawdown passes a −50% budget but is not a drawdown anyone
  should size against without a stress test; realised drawdown is not a stress
  drawdown.

## The gate that matters most

`HAS_LEDGER` fails 83 rows and `STAMPS_PRESENT` 30. Those are the same class of
problem the grounding work is clearing: statistics published with no per-trade
rows behind them, or rows that cannot be placed in time at all (7,318 trades carry
`stamp_kind=unknown` and no `entry_utc`). No statistical gate can rescue a row
whose evidence does not exist, which is why the grounding check stays the first
gate and this one runs after it.

## Usage

```
python3 tools/pick_rigor_gates.py                    # report + gate table
python3 tools/pick_rigor_gates.py --json PATH        # snapshot
python3 tools/pick_rigor_gates.py --check            # exit 2 while any row fails
```

`--check` currently exits 2 (289 blocked). It is a report, not a CI gate, until
the blocking classes shrink to something a maintainer can act on — arming it now
would just make the workflow permanently red and teach everyone to ignore it.

## Not done here

- No row's status was changed by this module. It measures; the ladder still
  decides, and promotion should read these gates deliberately rather than by
  accident.
- No CSCV/PBO harness. The right home for that is `research/theory_lab/*sweep*.json`
  where variants genuinely share a period grid; that is a separate piece of work
  with a real data source rather than a fabricated matrix.
