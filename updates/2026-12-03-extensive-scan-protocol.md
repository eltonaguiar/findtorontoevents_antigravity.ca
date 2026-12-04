# Extensive Scan Protocol - shared contract for per-asset-class analysis

**Status:** protocol (read-only). No live trading, no orders, no synthetic data.
**Applies to:** every `updates/2026-12-03-extensive-scan-<asset>.md` produced by later subtasks, and to
`trading_scan/asset_class_scan.py`.

---

## 1. Metric definitions

All metrics are computed over **closed picks with a numeric PnL only**. Open picks are
reported in the header (`open(excluded)`) but never enter a metric: an open pick's PnL is
a mark, not an outcome.

| Metric | Definition | Notes |
|---|---|---|
| `n` | count of closed picks with numeric PnL | denominator of everything below |
| `wins` / `losses` | `pnl > 0` / `pnl < 0` | `pnl == 0` is a **scratch**, not a win |
| `WR` | `wins / n` | win rate |
| `PF` | `gross profit / |gross loss|` | `INF` when there are no losses; `UNMEASURED` when there is no profit either |
| `avg` | mean PnL | in the pick's own PnL unit (usually %) |
| `median` | median PnL | resistant to a single outlier |
| `payoff` | `avg win / |avg loss|` | `UNMEASURED` when either side is absent |
| `wilson_lo` | Wilson 95% **lower** bound on WR, z = 1.96 | the coin-flip test statistic |
| `boot_lo` / `boot_hi` | percentile bootstrap 95% CI on mean PnL | 2000 resamples, fixed seed `20261203` |
| `top_symbol_pnl_share` | largest single-symbol share of total `|pnl|` | concentration check |
| `direction split` | long / short counts among picks with a direction | |
| score buckets | WR per score bucket `<50`, `50-65`, `65-80`, `>=80` | "score trust": does a higher score actually win more? |

## 2. Evidence gates

A number under a gate is **INSUFFICIENT_N**, never a winner. This is the only vocabulary
allowed for a claim:

| Gate | Rule | Applies to |
|---|---|---|
| G1 SUBPOP | `n >= 30` | any sub-population claim (a symbol, a score bucket, a strategy) |
| G2 CLASS | `n >= 100` | an asset-class-level claim |
| G3 COINFLIP | `wilson_lo > 0.50` | "beats a coin flip" |
| G4 EXPECT | `boot_lo > 0` | "positive expectancy" |

`PASS(>coinflip,+expectancy)` requires all applicable gates. `NO_EDGE_EVIDENCE` means the
sample is big enough but the evidence does not clear a gate. There is no third option, and
"looks good" is not one of them.

## 3. Honesty rules

1. **Intrabar-true beats ledger numbers.** When a pick can be re-resolved from real OHLC
   bars (high/low touched TP or SL inside a bar), prefer that resolution over the ledger's
   recorded PnL. If both exist, report both and label which is which. Never silently mix
   them in one population.
2. **No extrapolation from one symbol.** A result on `BTCUSDT` says nothing about
   `ETHUSDT`, and a result on 3 symbols says nothing about the asset class. Every
   class-level statement must stand on `n >= 100` across many symbols; otherwise it stays
   at the sub-population level, with the symbol named.
3. **State `UNMEASURED` when a metric cannot be computed.** Missing prices, no losses
   (payoff), no closed picks (everything) - write `UNMEASURED`, never `0`, never a guess,
   never a number borrowed from a neighbouring population.
4. **Open picks are not results.** Unrealised PnL is excluded from metrics.
5. **Every number carries a source.** In the per-asset docs, tag each figure with where it
   came from (`[SRC: data/dashboard_data.json 2026-12-03]`) or write `UNMEASURED`.
6. **No synthetic data.** Fixtures in code (like the scanner's selftest) are clearly
   labelled and never appear in a report as market evidence.
7. **Pre-registered variants only.** A variation is written down with its test *before*
   it is run. Post-hoc slicing until something is significant is forbidden.
8. **Multiple comparisons.** When testing `k` variants, say so, and require the gate to
   hold at `k`-adjusted strictness or label the result exploratory.

## 4. Output contract for per-asset subtasks

Each later subtask writes `updates/2026-12-03-extensive-scan-<asset>.md` (asset in
lowercase: `crypto`, `equity`, `forex`, `commodity`, `etf`, `futures`, `bond`,
`prediction`) with exactly these sections:

```markdown
# Extensive scan - <ASSET> - 2026-12-03

## Data sources
- <file or endpoint> - <what it contains> - <as-of timestamp/commit>
- <...>   (list every source; write UNMEASURED if a class has none)

## Metrics table
| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all <ASSET> | ... | ... | ... | ... | ... | ... | ... | [lo, hi] | INSUFFICIENT_N / PASS(...) |

## Passing sub-populations
- <symbol/strategy> - n=<n> - WR - wilson_lo - gate=PASS(...) - [SRC: ...]
- (none if empty - write "none")

## Weak/falsified populations
- <symbol/strategy> - n=<n> - WR - why it is weak or falsified - [SRC: ...]
- (none if empty - write "none")

## Suggested variations with pre-registered tests
| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| <e.g. only score>=80> | <...> | <wilson_lo vs 0.5 on n>=30> | <wilson_lo>0.5 and boot_lo>0> |

## Open questions
- <what could not be measured, and what data would settle it>
```

Rules for the document:
- The **Metrics table** must contain one row per population discussed downstream, and
  every row must carry a gate verdict.
- **Passing** only lists populations with a gate verdict starting `PASS`.
- **Weak/falsified** lists everything that is big enough but fails, plus anything that
  contradicts a prior claim.
- An empty section is written as `none`, never omitted.

## 5. Reference implementation

`trading_scan/asset_class_scan.py` implements sections 1-2 exactly (pure stdlib):

```sh
python3 trading_scan/asset_class_scan.py --selftest
python3 trading_scan/asset_class_scan.py --asset crypto --source <picks.json>
```

It prints `UNMEASURED` for any metric it cannot compute, applies G1-G4 in `gate_status()`,
and never contacts an exchange or places an order.
