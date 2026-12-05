# Hub rows with n=0 / BLOCKED_ON_DATA — what they need, 2026-12-04

156 rows. 65 have n=0. 51 of those are rules the registry itself marks as needing a
feed this repo does not carry; 4 are gates that never trade; 10 have an engine and
are simply waiting for a signal.

The headline finding: **none of the 51 is fixable with data already in this repo.**
The local-data rules were already measured — CM-04 (gold vs 10y real yield, n=97,
t=1.95), BD-02 (n=105, t=-0.7), BD-04 (n=85, t=0.99), BD-08 (n=143, t=0.81) and
BD-10 (n=122, t=-0.45) all run off the cached FRED series. What is left is a data
acquisition problem, not a coding one, so the fix for each row is a *source*.

## What changed in this pass

- **4 rows were mislabelled as blocked.** PC-03, PC-12 (liquidity/spread floors) and
  MC-03, MC-04 (holder-concentration, liquidity-lock) are gates, not signals: n=0 is
  the intended answer. They now carry a `GATE` status with that reason, instead of
  sitting in the blocked pile looking like unfinished work.
- **51 rows now say why they are blocked**, using the registry's own reason string,
  instead of showing `OBSERVE` with a silent n=0.
- **Every one of them lost its fake code link** (see the companion note on the
  blanket `registry_measure.py` default).

## The 51, by what would actually unblock them

### Free source exists, just not wired (12 rows)

| rows | needs | source |
|---|---|---|
| FX-05, CM-02 | CFTC positioning history | CFTC Socrata API (`publicreporting.cftc.gov`), free, no key |
| CR-03 | BTC dominance + majors | CoinGecko `/global` or DefiLlama coins (DefiLlama already reachable from this box) |
| CR-10 | hourly crypto bars | Binance klines — `tools/crypto_bars.py` already does this for the intraday sim |
| OP-10 | equity put/call ratio | CBOE daily market-statistics CSVs, free |
| CM-08 | inventory prints | EIA API v2, free key |
| FU-08 | FOMC calendar | Federal Reserve website; the *pricing* half still needs fed-funds futures |
| EQ-12, PC-02, PC-04, PC-06 | buybacks, splits, shelf/ATM, uplistings | SEC EDGAR full-text search, free but heavy (8-K parsing) |
| FU-07 | advance/decline line | not published as a clean API; would need a broad index scrape |

### Paid or licence-gated — no faithful free proxy exists (39 rows)

| rows | needs |
|---|---|
| OP-01/02/03/04/05/08/09, EQ-11, OP-06 | option chains with IV rank, 25-delta skew, open interest by strike, 0DTE — vendor only |
| CR-11, MC-02/06/07/10 | exchange netflow, social mentions, deployer history, wallet-level flows |
| PC-01/05/09/11, CR-03 (majors half) | a sub-$5 / microcap universe with float and short interest |
| PC-07, PC-08, PC-10 | halt records, intraday halts, premarket volume |
| FX-04, FX-08, FX-12, FU-03, FU-09, PC-07 | intraday/tick FX and futures, 15m event windows, session VWAP |
| CM-01, FU-10, FX-01 | futures contract curve, 2y rate differentials by pair |
| CM-06, CM-11 | refinery margins, official-sector gold purchases |
| EQ-10, EQ-03 | analyst revisions; EPS surprise (Nasdaq/yfinance — unreachable from this box today) |
| FU-04 | ES/NQ series (only CL/GC/HG/NG are cached) |

Two honest proxies were already tried and rejected on evidence, not on principle:
EQ-06 breadth (H-287) and EQ-09 low-vol quintiles (H-288).

## The 10 n=0 rows that are *not* blocked

COP-EMA/Rsi/Pattern/Gainer ×3 each (9 rows) plus T-FUTURES-01: they have a working
engine and a code link, and n=0 means the entry condition has not printed since the
trial started. That is a wait, not a defect — do not read it as failure or as quiet
success.

## What to do next, in order of return

1. Wire the 12 free sources above; CFTC and CBOE are the cheapest and unblock 3
   rows each with a daily-cadence history long enough to backtest.
2. Buy nothing for OP-* until the existing options-adjacent rows prove they have an
   edge; a chain subscription that feeds 9 rows with no validated prior is expensive
   evidence of nothing.
3. Leave the gates alone. They are working as designed.

PAPER ONLY. No orders, no capital.
