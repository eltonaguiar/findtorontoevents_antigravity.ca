# The hub now says when a strategy loses to the index, and something finally measures the n=0 rows

**Date:** 2026-12-03
**Files:** `tools/strategy_hub.py`, `tools/hub_observe_scan.py` (new), `tools/run_hub_observe_scan_cron.sh` (new)
**Artifacts:** `research/theory_lab/observe_ledger.json`, `docs/strategy_hub/strategies.{html,json}`

## 1. Benchmark honesty: "top row" no longer means "best in a vacuum"

A per-trade mean cannot answer the question anyone actually asks: *would holding the
index have beaten this?* Two rows were top-8 by t-stat while losing to SPY, and the
page presented them identically to rows that beat it.

`strategy_hub.py` now compounds each row's own trades into an equity curve and
compares the annualised result against SPY buy-and-hold **over the row's own
first-to-last trade dates**, so a 9-year strategy is never flattered by a 3-month
index window. Rows with fewer than 5 dated trades or under ~6 weeks get no verdict
rather than a noisy one.

Rules encoded:

- `BEATS_BENCHMARK` / `LAGS_BENCHMARK` is stored per row in `strategies_hub.json`
  and printed in the status cell (`LAGS SPY −4.0%/yr`) plus the drill-down.
- A row that **loses money** never prints "beats SPY", even if the index fell
  further in the same window — it prints `LOSES −12.3%/yr`. A smaller loss is not an edge.
- The TL;DR top pick **excludes** any row that lags SPY or has a non-positive
  annualised return, and the page states how many rows were excluded and which.

Current laggards (6): `FU-05 gap_fill`, `LAB-BOND-TLT200`, `LAB-EQUITY-SPY200`,
`HERMES-01`, `HERMES-05`, `HERMES-06`. The two named in the request:

| Row | Strategy ann. | SPY same window | Verdict |
|---|---|---|---|
| `LAB-EQUITY-SPY200` | +8.2% | +12.2% | LAGS 4.0%/yr over 8.7y |
| `HERMES-01` | +2.9% | +10.2% | LAGS 7.3%/yr over ~2y |

Still the top two by excess: `HERMES-02` (+35.7% vs +9.6%) and `FU-06` (+29.3% vs
+12.7%, with a −41% drawdown).

## 2. The n=0 scanner: measures what it can prove, refuses the rest

Audit first: **114 rows at n=0, and all 114 already had a `code_path` that exists on
disk.** Nothing was missing except a runner — 97 rows declared `data_source:
yfinance` and no engine had ever touched them.

`tools/hub_observe_scan.py` measures the subset whose registered name maps onto a
daily family it can evaluate honestly: `trend`, `breakout`, `momentum`,
`rsi_reversion`, `zscore_fade`. Entries fill at the **next bar's open**, so no rule
trades a price it could not see.

Result of the first run: **16 rows measured**, 64 unmapped, 12 blocked by class.
n=0 falls **114 → 100**; the ladder is untouched (`CANDIDATE 2`, `ELIMINATED 3`).

Three failure modes were found and fixed during that first run, each of which had
already produced a wrong artifact:

1. **Family match on prose measured the wrong rule.** Matching keywords in `rule`
   text gave identical trade lists to rows that are not the same rule — five FX rows
   collapsed onto one zscore family, two ETF rows onto one trend filter. Matching is
   now on the row's **name** only, and rows that still share an identical trade
   fingerprint are folded into the canonical row as `duplicate_rules` instead of
   being published as separate evidence.
2. **Proxy evidence advanced the ladder.** The first merge pushed 6 rows to
   ELIMINATED and 1 to CANDIDATE on family proxies. `measure_note` is now stamped on
   every proxy row and the status computation **caps it at OBSERVE**: a proxy may
   neither promote nor kill a row.
3. **The scanner was self-erasing.** It selected rows with `n == 0`, so its own
   evidence made those rows `n > 0` and the next run dropped them (16 rows → 5).
   Selection now includes rows previously measured by this scanner; two consecutive
   runs both report 16 measured and n=0 = 100.

NOT_MEASURABLE is explicit, not silent: OPTIONS (no historical IV/OI), PENNY (no
survivorship-free panel). Options and the seven intraday futures rules stay blocked.

## 3. Cron

`tools/run_hub_observe_scan_cron.sh` runs scan → seed-self → a one-line `HEALTH`
record (rows, n=0, status counts) so a silent stop shows up in the log.

Installed (append-only, existing entries preserved):

```
40 6 * * * cd <repo> && flock -n /tmp/hub_observe_scan.lock ./tools/run_hub_observe_scan_cron.sh
```

Daily, not hourly, because the panel is daily bars: a second run inside one session
cannot close a new trade, it only rewrites identical numbers.

## Verification

```
python3 tools/hub_observe_scan.py        # 16 measured, 64 unmapped, 12 blocked
python3 tools/strategy_hub.py --seed-self
python3 tools/strategy_hub.py --check    # 144 strategies, 6 agents, 0 errors
./tools/run_hub_observe_scan_cron.sh     # exit 0, HEALTH line written
```

Idempotency check: two consecutive scans both report `measured 16` and leave n=0 at
100. Benchmark check: `lagging: 6`, `LAGS SPY` appears in the rendered status column.

## Residual risk

The 16 measured rows are **BACKTEST on a representative basket**, not forward fills;
their status deliberately stays OBSERVE, so they must not be read as wins. The 64
unmapped rows are unmapped because their rules need data this panel does not have
(COT positioning, option chains, advance-decline), not because the code is broken.
