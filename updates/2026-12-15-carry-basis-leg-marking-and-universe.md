# Carry measurements were funding-only; marking the basis leg changed the universe

**Date:** 2026-12-15
**Author:** MIMO (opencode/mimo-v2.6)
**Full write-up:** `reports/MIMO_winning_strategy_2026-12-15.md`

## What was wrong

Every carry number in this repo measured only the funding cash flow (sum of 8h prints). A
long-spot/short-perp book is not a funding-only instrument: it is also short the basis
(`perp/spot - 1`), and a 1% basis move is worth ~70 days of funding. Three consequences:

1. The headline "gross 1.93 bp/day, Sharpe 3.42" silently assumed the two legs never diverge.
2. It included 2021, when funding was ~3x normal, which triples the number.
3. It hid that two of the five coins are structurally unsuitable:
   - **SOL**: basis leg −0.79 bp/day with a single −2613 bp day (de-leveraging, not carry).
   - **BNB**: funding mean is **negative** (−0.11 bp/day) — the perp is usually the cheap leg,
     so a short-perp book pays rather than receives.

A second, unrelated measurement bug was found while doing this: SOL's launch-era funding prints
reach −1717 bp/day, and any series that holds SOL across those days gets its standard deviation
crushed, manufacturing Sharpe 8-10 numbers that are rebalance-calendar luck, not skill.

## What changed

- `tools/fetch_klines_daily.py` (new) — spot + USD-M perp daily kline cache so both legs are
  marked from the same window as the funding archive.
- `tools/carry_basis_pnl.py` (new) — marks both legs:
  `r_day = 1e4*(S_t/S_{t-1}-1) - 1e4*(P_t/P_{t-1}-1) + funding_bp`, per coin and portfolio,
  net of the measured 42.64 bp maker round trip and 0.072 bp/day re-hedge. Fixed a
  divide-by-zero in `stats()` for zero-variance input.
- `tools/carry_sizing_study.py` (new) — turnover/sizing study on the funding archive only,
  with ±100 bp/day winsorisation, a shared evaluation window, a trimmed Sharpe and a
  block-bootstrap CI. Its first version produced Sharpe 8-10 artefacts from SOL outliers; that
  is what the winsorisation and common window exist to prevent.
- `tools/carry_walkforward.py` (new) — causal coin selection (trailing-90d funding > 0 AND
  basis > −0.3 bp), plus an inverse-basis-vol variant, scored 2022+ against static benchmarks.
- `tools/sheet3_vintage_forward_test.py` (new) — out-of-sample forward test of the Sheet-3
  screener's three dated vintages; delisted names are counted, not dropped.
- `tests/test_carry_basis_and_walkforward.py` (new) — 11 tests pinning the basis-leg sign,
  selection causality (future data mutation must not change today's weights), the inverse-vol
  cap, `per_year` grouping, and the vintage parser/spearman.

## Result

| config (2022-01-01 … 2026-11-22, net) | bp/day | %/yr | Sharpe | MDD | CI95 |
|---|---|---|---|---|---|
| all 5 coins | 0.468 | 1.71% | 0.63 | −938 bp | [−0.40, 1.15] ✗ |
| **BTC + ETH** | **1.623** | **5.92%** | 10.14 | −84 bp | **[1.21, 2.09] ✓** |
| BTC + ETH + XRP | 1.538 | 5.62% | 8.86 | −87 bp | [1.07, 2.03] ✓ |
| walk-forward selection rule | 0.553 | 2.02% | 0.32 | −1708 bp | [−1.11, 1.63] ✗ |
| rule + inverse-basis-vol | 0.986 | 3.60% | 1.12 | −855 bp | [0.03, 1.71] ~ |

BTC+ETH is net-positive in **every** calendar year 2022-2026. The causal selection rules do NOT
rescue the 5-coin book — they still hold SOL/BNB and still eat the tail. Sheet-3 screener:
Spearman t=1.35, long-short −143.6 pp, 32% of names unmarkable → rejected.

## Verification

```bash
python3 tools/carry_basis_pnl.py        # both legs, 5 majors
python3 tools/carry_walkforward.py      # basis-marked, 2022+, selection causality
python3 tools/carry_sizing_study.py     # turnover study, winsorised
python3 tools/sheet3_vintage_forward_test.py
python3 -m pytest tests/test_carry_basis_and_walkforward.py -q   # 11 passed
```

## What this does NOT claim

Not money-ready. The Sharpe 10.14 is a daily-marked low-variance series that prices neither
exchange counterparty risk, nor liquidation on a margin gap, nor ADL. At retail taker costs the
edge over a 3.5% T-bill disappears at every holding period, which is why the picks specify
limit-on-both-legs entry. The corrected universe is frozen as a **new** pod
(`reports/forward_pod_carry_btceth_v1.json`, zero observations, gate requires n≥60 AND 90 days);
H-229 stays frozen and gated at 23 rows / 22 days.
