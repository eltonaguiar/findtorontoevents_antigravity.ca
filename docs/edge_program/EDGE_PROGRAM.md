# Edge Program — per asset class

Status: **first certified run 2026-12-15.** This is a research protocol, not a
profit claim. Nothing here is money-ready until a row reaches `PROVEN` under
the frozen gates below on data it has never seen.

## The rule this program encodes

A 53–55 % directional edge at 1:1 R:R does not clear 10–20 bp round-trip
cost, let alone DSR at fleet multiplicity N >= 218. So every hypothesis here
must (a) name the payer, (b) expect gross move >= 4x measured cost, (c) be
low-turnover (weekly/monthly/event), and (d) be judged on **benchmark-excess
net return**, never raw return.

## Frozen gates (all must pass, same for every class)

| Gate | Bar |
|---|---|
| G1 sample | n >= 100 independent trades (or >= 36 monthly marks) |
| G2 day-cluster bootstrap | 95 % CI lower bound of mean excess > 0 at **2x measured cost** (B = 10,000, clusters = exit date) |
| G3 DSR | Deflated Sharpe on excess >= 0.95 with fleet N = 218 (skew/kurtosis corrected) |
| G4 concentration | top-1 symbol <= 35 % of cumulative PnL |
| G5 halves | mean excess > 0 in both halves (split at median entry date) |
| G6 benchmark | excess measured vs passive hold of the same asset/universe (or stated benchmark) |

Verdict mapping: all pass -> `PROVEN`; n < 100 or no data -> `INSUFFICIENT_DATA`;
mean excess <= 0 with bootstrap upper bound < 0 -> `KILLED`; otherwise
`NOT_PROVEN`. `PROVEN` is only ever assigned by the runner, never by hand.

## Per-class plan

| Class | Hypothesis (payer) | Data today | First test |
|---|---|---|---|
| FUTURES | TSMOM across ES/CL/GC/HG/NG/SI (payer: hedger roll pressure + slow macro drift) | front-month proxies in hub_scan; **not roll-adjusted** | 21-session sign, hold 21, cost 3 bp RT |
| COMMODITY | 12-1 cross-sectional momentum GLD/COPX/DBA/GC/HG/SI (payer: producer hedging pressure) | ETF proxies only, no term structure | rank long top-1, hold 21, cost 12.64 bp (2x measured) |
| BOND | TLT 20d SMA long/flat (payer: duration risk transfer) | daily ETFs; **price-only, coupons missing** | hold 21, cost 10 bp |
| CRYPTO | 21d TSMOM on 10 majors (payer: leveraged retail long bias) | daily spot; funding cache exists but thin | hold 7, cost 20 bp (2x measured) |
| EQUITY | 12-1 cross-sectional momentum SPY/QQQ/IWM/AAPL/MSFT/NVDA vs SPY (payer: institutional slow accumulation) | daily ETFs+names; **no survivorship-free PIT set** | long top-2, hold 21, cost 20 bp |
| FOREX | 63d momentum, dollar-neutral 12 pairs (payer: central-bank repricing) | daily pairs; **no yields/skew/COT in cache** | hold 21, cost 15.06 bp (2x measured), benchmark cash |
| ETF | Sleeve C risk-parity + 12m trend as **core risk control** (not alpha) | daily ETFs | monthly rebalance; judged on DD/Sharpe vs 60/40, no alpha verdict |
| MEME | none until labels + outcomes are clean | picks exist, outcomes thin | park |
| PENNY_STOCK | none until at_signal_outcomes is wired | 0 outcome rows | park |
| MUTUAL_FUND | none until real NAV history | synthetic mf2 series | park |
| OPTIONS | none until contract bars exist | 0 historical contract bars | defer |

## Kill rules

A class is `KILLED` when the bootstrap upper bound of mean excess is < 0 at
2x cost. Re-testing a killed family requires a new pre-registration with a
different signal (not a parameter sweep). Any parameter edit after the hash
in `research/edge_program/specs.json` is committed voids the run.

## How to run

```
python tools/edge_program.py --data-root data/cache/hub_scan \
  --specs research/edge_program/specs.json \
  --out audit_dashboard/data/audit4_edge_program.json
```

Then `python tools/audit4_build.py` renders section 15 of /audit4 from that
artifact. The artifact records the spec hash so a rerun can prove nothing
moved.

## What is still missing (honest list)

- Contract-level roll-adjusted futures series and roll yields.
- Total-return (coupon-adjusted) bond data.
- Survivorship-free PIT equity universe with delisted names.
- FX yields, risk reversals, COT (timestamped Friday releases).
- Crypto perp funding/OI/basis history per venue (a thin cache exists).
- Intrabar (1m/5m) bars for first-touch TP/SL ordering. Until then the
  daily runner cannot honestly claim stop-first semantics; exits are
  time-based only and the artifact says so.
