# Unblocking the `n=0` rows: two new edges, one hub bug, and what can't be fixed

Date: 2026-12-04
Tools: `tools/hub_unblock_daily.py` (new), `tools/strategy_hub.py` (fix)
Data: `reports/stablecoin_supply_history.csv` (new, committed snapshot)

## The question

78 of 156 hub rows sat at `n=0` — declared rules that had never been measured. Three
separate causes hide behind that single number, and only one of them is "no data".

## 1. Measured: five rules that only lacked a local data path

Each was run on next-bar-open fills with the repo's own cost model, split
IS ≤ 2018-12-31 / OOS ≥ 2019-01-01 (fixed before the first run).

| id | rule | n | mean/trade | t | OOS n | OOS mean | OOS t | verdict |
|---|---|---|---|---|---|---|---|---|
| **CR-05** | stablecoin supply +1% w/w → long BTC/ETH 5 bars | 488 | **+1.091%** | **2.64** | 444 | **+1.344%** | **3.21** | **PASS (OOS)** |
| **EQ-07** | VIX/VIX3M < 0.9 → long SPY, exit > 1.0 | 56 | **+2.008%** | **2.08** | 21 | +2.842% | 1.42 | **PASS (full sample)** |
| CR-04 | Fri→Sun gap > 2 ATR fade, BTC/ETH | 74 | +0.665% | 1.31 | 46 | +1.193% | 1.77 | WEAK |
| EQ-06 (proxy) | panel advance/decline, 10d EMA cross 1.5 | 248 | +0.260% | 0.89 | 51 | +0.361% | 0.53 | REJECTED (H-287) |
| EQ-09 (proxy) | lowest 60d vol of 6 names, monthly, excess vs SPY | 406 | +0.664% exc. | 2.56 (IS) | 95 | −0.010% exc. | −0.03 | REJECTED (H-288) |

Stability, since a t-statistic alone is not enough to promote a rule:

- **CR-05**: 7 of 9 positive years; both symbols positive (BTC +0.87%, ETH +1.31%);
  bootstrap 95% CI of the mean **[+0.32%, +1.91%]**, excludes zero. 2022 loses −3.56%,
  which is the honest shape of it: stablecoin supply grows in expansions, so this is a
  bull-regime long, not a market-neutral edge. Treat it as a regime filter.
- **EQ-07**: 15 of 19 positive years, CI **[+0.22%, +3.98%]**. Only 56 trades in 20 years
  because the regime holds for weeks at a time, so the OOS half has 21 trades and cannot
  confirm on its own — the claim rests on the full-sample t=2.08 and the year spread.
- **CR-04**: CI **[−0.33%, +1.62%]** includes zero. Not proven; left as OBSERVE.
- **EQ-09** is the cautionary one: long-only it looks like +1.44%/mo (t=3.95), but scored
  as the rule's own relative claim (excess vs SPY) it is +0.66% IS and **−0.01% OOS**. The
  headline was index beta. The ledger entry now carries a beta warning so nobody reads the
  positive number as alpha.

**Roster candidates: EQ-07 and CR-05.** Neither is money-ready: both are BACKTEST tier, so
the ladder caps them at CANDIDATE until forward paper evidence exists.

## 2. Fixed: measured rules that displayed `n=0` because of ingestion

Seven rules had hundreds of trades in `research/theory_lab/observe_ledger.json` while the
page showed `n=0`:

| id | trades in ledger | displayed before |
|---|---|---|
| CR-01 funding_extreme_fade | 109 | n=0 |
| FX-03 asian_range_breakout | 111 | n=0 |
| FX-07 rate_differential_momentum | 166 | n=0 |
| FX-11 cb_divergence_trend | 478 | n=0 |
| CM-10 ag_weather_premium_fade | 104 | n=0 |
| MC-01 new_listing_fade | 41 | n=0 |
| T-CRYPTO-08 session VWAP reversion | 100 | n=0 |

Cause: the ledger merge lived only inside `seed_self()`, which builds its rows from
`research/theory_registry_*.py` — the file that was never committed (see
`updates/2026-12-04-strategy-hub-pick-audit-and-code-links.md`). With the registry absent,
rows are loaded from the committed submission instead, so the merge never ran and the
evidence was invisible.

Fix: `apply_measured_ledgers(rows)` runs right after `ingest()` and attaches a ledger's
trades to any row still reporting `n=0`, matching by row name. It never touches a row that
already has evidence.

Effect: **78 → 65 rows at n=0**, and the ladder reacted honestly — CR-01 (−1.46%, t=−1.23)
and FX-03 (−0.11%) moved to ELIMINATED, i.e. the fix kills rules as well as it revives them.

## 3. Not fixable: the families with no free data

I consulted a reasoning model (`/ask*` path; Ring 2.6 1T is no longer free — HTTP 404) with
the full blocked list. The answer, which matches what the repo can support:

- **Options (9 rows)** — no credible free source of historical chains, IV rank, skew, OI or
  max pain. Underlying OHLC cannot proxy these constructs; any "proxy" would be a different
  hypothesis wearing the rule's name. **Leave BLOCKED_ON_DATA.**
- **Penny (11 rows)** — no survivorship-bias-free free history of sub-$5 names with float,
  dilution, halts or short interest. A screen on today's symbols would be pure survivorship
  bias. **Leave BLOCKED_ON_DATA.**
- **Futures intraday (4 of 6)** — VWAP fade and time-of-day need intraday bars; roll yield
  needs two contract maturities. The daily-only ones remain reachable later.
- **Crypto netflow / dominance (2)** — no free historical exchange-flow series; the
  BTC-share-of-BTC+ETH "proxy" is degenerate and was not used.

So the honest state for those 20+ rows is "needs paid data", not "not yet tried". That is a
different fact from the seven rows in section 2, and the hub should eventually say so.

## Verification

- `python3 tools/hub_unblock_daily.py` reproduces every number above; it reads the committed
  supply history, so the CR-05 result does not depend on network at review time.
- `python3 -m py_compile tools/strategy_hub.py` passes; regenerating moves 78 rows at n=0 to
  65 and writes the page.
- Hypotheses H-287 and H-288 are recorded REJECTED with their numbers in
  `reports/hypothesis_registry.json`.

PAPER ONLY. No orders, no capital, no live picks from any of this.
